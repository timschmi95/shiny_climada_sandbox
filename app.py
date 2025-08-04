import matplotlib.pyplot as plt
import cartopy.crs as ccrs
import cartopy.feature as cfeature
import geopandas as gpd
import pandas as pd
from pathlib import Path

# Import data from shared.py
from shared import haz_nc, haz, canton_list, exp_ch_init
import scClim as sc


from shiny import reactive
from shinywidgets import render_widget, output_widget
import ipyleaflet as ipyl
import leafmap as lm
import numpy as np


from climada.entity import Exposures, ImpactFuncSet
from climada.engine import ImpactCalc
import io
import base64
from shiny import App, ui, render, reactive, Inputs, Outputs, Session
from ipywidgets import Layout, HTML, Image
import warnings

#Define constants and variables
ch_ext = (2485015, 2837016, 1075215, 1299782) #EPSG:2056
app_dir = Path(__file__).parent



# Set up the webpage UI
app_ui = ui.page_sidebar(
    ui.sidebar(
        ui.input_select("day", "Select date", choices=["2021-06-21", "2021-06-28","2021-07-12"]),
        ui.input_switch("show_canton", "Show cantonal borders", value=True),
        ui.input_switch("show_hazard", "Show hazard data", value=True),
        ui.input_switch("show_exposure", "Show exposure data", value=False),
        ui.input_switch("show_impact", "Show impact data", value=False),
        ui.input_select("canton", "Select canton", choices=["None", *canton_list], selected="None"),
        ui.input_switch("zoomable", "Zoomable map", value=True),
        ui.download_button("exp_template","Download Exposure Template", class_="btn-primary"),
        ui.input_file("exp_input", "Upload Exposure Data", accept=".csv", multiple=False),
        ui.input_action_button("apply_exp", "Use custom exposure",class_="btn-success"),
        ui.input_action_button("apply_exp_def", "Use default exposure",class_="btn-success"),
        # ui.input_switch("use_carto_basemap", "Use CartoDB basemap", value=False),
    ),

    ui.layout_columns(

        ui.card(
            ui.card_header("Visualization of Hazard, Expsoure, and Impact"),
            ui.panel_conditional(
                "input.zoomable === false",
                    ui.div(
                        ui.output_plot("climada_haz"),
                        class_="d-flex justify-content-center"
                    ),
            ),

            ui.panel_conditional(
                "input.zoomable === true",
                    ui.div(
                        output_widget("map"),
                        class_="d-flex justify-content-center"
                    ),
            ),
        ),

        ui.card(
            ui.card_header("Impact summary"),
            ui.output_text("tot_impact"),
            ),
        col_widths={9,3},
    ),

    title="Demonstrator website: Hail impact calculation"
)

# Define the server logic
def server(input: Inputs, output: Outputs, session: Session):

    exp_ch = reactive.Value(exp_ch_init)

    # print(exp_ch.get().gdf.head())

    @output
    @render.text
    def tot_impact():
        if input.day() != "None":
            event_idx = np.where(imp().event_name == f"ev_{input.day()}")[0]
            imp_at_event = imp().at_event[event_idx][0]

            return f"{input.day()}: Expected {int(imp_at_event)} damaged buildings"
        return "No valid day selected."

    @reactive.calc
    def imp():
        impf = sc.get_emanuel_impf(v_thresh=8.6, v_half=66.9, scale=0.118, power=3)
        impfset = ImpactFuncSet([impf])

        imp = ImpactCalc(exp_ch.get(),impfset, haz).impact(save_mat=True)
        print(f"TOTAL AAI impact: {imp.aai_agg}")
        return imp

    #uploading exposure data
    # @reactive.event(input.apply_exp)
    # @reactive.calc
    @reactive.effect
    @reactive.event(input.apply_exp)
    def update_exposure():
        print("Updating exposure data...")
        if input.exp_input():
            df = pd.read_csv(input.exp_input()[0]['datapath'])
            exp_user = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df['longitude'], df['latitude'], crs='EPSG:4326'))
            print(exp_user.head())
            exp_user = Exposures(exp_user)
            exp_user.gdf['impf_'] = np.full_like(exp_user.gdf.shape[0], 1)
            exp_ch.set(exp_user)

    @reactive.effect
    @reactive.event(input.apply_exp_def)
    def update_exposure_def():
        print("Updating exposure data to default...")
        exp_ch.set(exp_ch_init)


    @output
    @render.download(filename="exposure_template.csv")
    def exp_template():
        # Create an empty DataFrame with the desired columns
        template_df = pd.DataFrame(columns=["latitude", "longitude", "value"])
        # Convert to CSV string
        # return template_df.to_csv(index=False)

        with io.BytesIO() as buf:
            template_df.to_csv(buf, index=False)
            # buf.seek(0)
            yield buf.getvalue()


    @output
    @render.text
    def selected_day():
        return f"Selected day: {input.day()}"

    @output
    @render.plot
    def climada_haz():
        fig, ax = plt.subplots(subplot_kw={"projection": ccrs.epsg(2056)},figsize=(8,5))
        if input.show_canton():
            sc.plot_canton(ax, canton='all')
        else:
            ax.add_feature(cfeature.BORDERS, linestyle='--', edgecolor='grey')


        if input.show_hazard():
            _, plot = sc.plot_nc(haz_nc.MZC.sel(time=input.day()), ax=ax, crs='EPSG:2056',
                                            cbar=False, borders=False, return_plot=True, zorder=1.5)
            plt.colorbar(plot, ax=ax, label='Maximum Expected Severe Hail Size [mm]', pad=0.01)
            ax.set_title(f"Maximum Expected Severe Hail Size for {input.day()}")

        if input.show_exposure():
            c=sc.plot_exp(exp_ch.get(), ax, cmap="Blues", linewidth=0, zorder=0.5, vmin=1)
            plt.colorbar(c, ax=ax, label='Exposure [#buildings]', pad=0.01)

        if input.canton() != "None":
            cmap = plt.get_cmap('Reds')
            cmap.set_under('white', alpha=0)
            sc.plot_nc(haz_nc[f'in_{input.canton()}'].astype(float), ax=ax,
                                  crs='EPSG:2056', cbar=False, borders=False, cmap=cmap, vmin=0.1)

        if input.show_impact():
            event_idx = np.where(imp().event_name == f"ev_{input.day()}")[0]
            imp_arr = imp().imp_mat[event_idx,:].toarray().squeeze()

            indices = imp_arr > 0
            c = ax.hexbin(imp().coord_exp[:,1][indices], imp().coord_exp[:,0][indices], imp_arr[indices],
                          reduce_C_function=np.sum, transform=ccrs.PlateCarree(), cmap='Reds',
                          vmin=1, linewidths=0, edgecolors='black', zorder=2, gridsize=60)
            plt.colorbar(c, ax=ax, label='Impact [#buildings]', pad=0.01)

        ax.set_extent(ch_ext, crs=ccrs.epsg(2056))




    @output
    @render_widget
    def map():
        # Create layout with 1.5:1 aspect ratio
        map_layout = Layout(width='600px', height='500px')
        # Add basemap based on input
        basemap = ipyl.basemaps.CartoDB.Positron #if input.use_carto_basemap() else ipyl.basemaps.OpenStreetMap.Mapnik


        m = ipyl.Map(zoom=7, center=(46.8182, 8.2275), layout=map_layout, basemap=basemap, scroll_wheel_zoom=True)
        # m = lm.Map(zoom=7, center=(46.8182, 8.2275), layout=map_layout, basemap=basemap)

        if input.show_exposure():

            gdf_ch_subs =  exp_ch.get().gdf.dropna(subset=['value'])    #gdf_ch.dropna(subset=['value'])  # Drop rows with NaN values in 'value' column
            gdf_4326 = gdf_ch_subs.to_crs(epsg=4326)  # Convert to WGS84 for Leaflet compatibility
            gdf_Mercator = gdf_ch_subs.to_crs(ccrs.Mercator())  # Convert to Web Mercator for plotting
            norm = plt.Normalize(gdf_4326['value'].min(), gdf_4326['value'].max())

            # Create a scatter plot of exposure points
            figExp, axExp = plt.subplots(figsize=(8, 8))
            exp_data = gdf_4326['value'].values
            scatter = axExp.scatter(gdf_Mercator.geometry.x,
                                    gdf_Mercator.geometry.y,
                                    c=exp_data, cmap='Blues',
                                    # norm=norm,
                                    vmin=gdf_4326['value'].min(),
                                    vmax=gdf_4326['value'].max(),
                                    s=9, marker='s')

            axExp.set(xlim=(gdf_Mercator.geometry.x.min(), gdf_Mercator.geometry.x.max()),
                      ylim=(gdf_Mercator.geometry.y.min(), gdf_Mercator.geometry.y.max()))
            axExp.axis('off')
            plt.tight_layout(pad=0)
            bufExp = io.BytesIO()
            plt.savefig(bufExp, format='png', bbox_inches='tight', pad_inches=0, transparent=True, dpi=300)
            plt.close(figExp)
            bufExp.seek(0)
            exp_data_url = 'data:image/png;base64,' + base64.b64encode(bufExp.read()).decode('utf-8')
            exp_raster = ipyl.ImageOverlay(
                url=exp_data_url,
                bounds=[[gdf_4326.geometry.y.min(), gdf_4326.geometry.x.min()],
                        [gdf_4326.geometry.y.max(), gdf_4326.geometry.x.max()]],
                name='Exposure Points',
                opacity=0.7
            )
            m.add_layer(exp_raster)

            # Add a colorbar to the map
            buf_colorbar = sc.get_colorbar_data(scatter, label='Exposure [#buildings]')
            sc.add_colorbar_to_map(m, buf_colorbar, position='bottomright')

            ##### Only works with leafmap, not ipyleaflet ####################
            # m.add_colormap(
            #     "Blues",
            #     label="Exposure [#buildings]",
            #     width=8.0,
            #     height=0.4,
            #     orientation="horizontal",
            #     vmin=gdf_4326['value'].min(),
            #     vmax=gdf_4326['value'].max(),
            #     # norm=norm,
            # )


        if input.show_impact():
            event_idx = np.where(imp().event_name == f"ev_{input.day()}")[0]
            imp_arr = imp().imp_mat[event_idx,:].toarray().squeeze()

            indices = imp_arr > 0
            imp_coord_4326 = gpd.points_from_xy(imp().coord_exp[:,1][indices], imp().coord_exp[:,0][indices], crs='EPSG:4326')
            imp_coord_merc = imp_coord_4326.to_crs(ccrs.Mercator())

            figImp, axImp = plt.subplots(figsize=(8, 8))
            scatter = axImp.scatter(imp_coord_merc.x, imp_coord_merc.y, c=imp_arr[indices],
                                    cmap='Reds', norm=plt.Normalize(0, imp_arr.max()), s=9, marker='s')
            axImp.set(xlim=(imp_coord_merc.x.min(), imp_coord_merc.x.max()),
                      ylim=(imp_coord_merc.y.min(), imp_coord_merc.y.max()))
            axImp.axis('off')
            plt.tight_layout(pad=0)
            bufImp = io.BytesIO()
            plt.savefig(bufImp, format='png', bbox_inches='tight', pad_inches=0, transparent=True, dpi=300)
            plt.close(figImp)
            bufImp.seek(0)
            imp_data_url = 'data:image/png;base64,' + base64.b64encode(bufImp.read()).decode('utf-8')
            imp_raster = ipyl.ImageOverlay(
                url=imp_data_url,
                bounds=[[imp_coord_4326.y.min(), imp_coord_4326.x.min()],
                        [imp_coord_4326.y.max(), imp_coord_4326.x.max()]],
                name='Impact Points',
                opacity=0.9
            )
            m.add_layer(imp_raster)

            # Create colorbar for impact
            buf_imp_cbar = sc.get_colorbar_data(scatter, label='Impact [#buildings]')
            sc.add_colorbar_to_map(m, buf_imp_cbar, position='topright')


        if input.day() != "None" and input.show_hazard():
            # Remove previous haz_raster layer if it exists
            for layer in list(m.layers):
                if isinstance(layer, ipyl.ImageOverlay) and "Hail Hazard" in getattr(layer, "name", ""):
                    m.remove_layer(layer)


            min_lat = float(haz_nc.lat.min())
            max_lat = float(haz_nc.lat.max())
            min_lon = float(haz_nc.lon.min())
            max_lon = float(haz_nc.lon.max())

            fig2, ax2 = plt.subplots(figsize=(8, 8))
            haz_data = haz_nc.sel(time=input.day() )['MZC']
            ax2.pcolormesh(haz_nc.x_merc, haz_nc.y_merc, haz_data, cmap='viridis')

            ax2.axis('off')
            plt.tight_layout(pad=0)
            buf2 = io.BytesIO()
            plt.savefig(buf2, format='png', bbox_inches='tight', pad_inches=0, transparent=True, dpi=300)
            plt.close(fig2)
            buf2.seek(0)
            haz_data_url = 'data:image/png;base64,' + base64.b64encode(buf2.read()).decode('utf-8')

            # Create the raster with correct bounds
            haz_raster = ipyl.ImageOverlay(
                url=haz_data_url,
                bounds=[[min_lat, min_lon], [max_lat, max_lon]],
                name=f'Hail Hazard for {input.day()}',
                opacity=0.7
            )
            m.add_layer(haz_raster)

            #add colorbar
            buf_haz_cbar = sc.get_colorbar_data(ax2.collections[0], label='Maximum Expected Severe Hail Size [mm]')
            sc.add_colorbar_to_map(m, buf_haz_cbar, position='bottomleft')

        if input.day():
            # Print all map layers
            print("Map layers:")
            for i, layer in enumerate(m.layers):
                layer_type = type(layer).__name__
                layer_name = getattr(layer, "name", f"Layer {i}")
                print(f"  {i}: {layer_name} ({layer_type})")

        if input.canton() != "None":
            cmap = plt.get_cmap('Reds')
            cmap.set_under('white', alpha=0)

            canton_data = haz_nc[f'in_{input.canton()}'].astype(float)
            min_lat3 = float(canton_data.lat.min())
            max_lat3 = float(canton_data.lat.max())
            min_lon3 = float(canton_data.lon.min())
            max_lon3 = float(canton_data.lon.max())
            fig3, ax3 = plt.subplots(figsize=(8, 8))
            ax3.pcolormesh(canton_data.x_merc,canton_data.y_merc,canton_data, cmap=cmap, vmin=0.1)
            ax3.axis('off')
            plt.tight_layout(pad=0)
            buf3 = io.BytesIO()
            plt.savefig(buf3, format='png', bbox_inches='tight', pad_inches=0, transparent=True, dpi=300)
            plt.close(fig3)
            buf3.seek(0)
            canton_data_url = 'data:image/png;base64,' + base64.b64encode(buf3.read()).decode('utf-8')
            canton_raster = ipyl.ImageOverlay(
                url=canton_data_url,
                bounds=[[min_lat3, min_lon3], [max_lat3, max_lon3]],
                name=f'{input.canton()} Canton',
                opacity=0.5,
                z_index=11
            )
            m.add_layer(canton_raster)


        m.add_layer(ipyl.LayersControl()) #Only works with ipyleaflet, not leafmap


        return m

app = App(app_ui, server)