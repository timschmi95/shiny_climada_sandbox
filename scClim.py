from pathlib import Path
import numpy as np
import matplotlib.pyplot as plt
from mpl_toolkits.axes_grid1 import make_axes_locatable
from matplotlib import colors
import io
import cartopy.crs as ccrs
import cartopy.feature as cf
import cartopy.io.shapereader as shpreader
from shapely.ops import unary_union



from climada.entity import ImpactFunc

import ipyleaflet as ipyl
from ipywidgets import Layout, HTML, Image


app_dir = Path(__file__).parent

def get_emanuel_impf(v_thresh=20, v_half=60, scale=1e-3,power=3,
                    impf_id=1, intensity=np.arange(0, 110, 1),
                    intensity_unit='mm',haz_type='HL'):
    """
    Init TC impact function using the formula of Kerry Emanuel, 2011:
    https://doi.org/10.1175/WCAS-D-11-00007.1

    Parameters
    ----------
    impf_id : int, optional
        impact function id. Default: 1
    intensity : np.array, optional
        intensity array in m/s. Default:
        5 m/s step array from 0 to 120m/s
    v_thresh : float, optional
        first shape parameter, wind speed in
        m/s below which there is no damage. Default: 25.7(Emanuel 2011)
    v_half : float, optional
        second shape parameter, wind speed in m/s
        at which 50% of max. damage is expected. Default:
        v_threshold + 49 m/s (mean value of Sealy & Strobl 2017)
    scale : float, optional
        scale parameter, linear scaling of MDD.
        0<=scale<=1. Default: 1.0
    power : int, optional
        Exponential dependence. Default to 3 (as in Emanuel (2011))

    Raises
    ------
    ValueError

    Returns
    -------
    impf : ImpfTropCyclone
        TC impact function instance based on formula by Emanuel (2011)
    """

    #Get the function values. Note that invalid input parameters are checked
    # within get_emanuel_vals(). (e.g. V_half <= V_thresh)
    v_temp = get_emanuel_vals(intensity,v_thresh,v_half,scale,power)

    impf = ImpactFunc(haz_type=haz_type, id=impf_id,intensity=intensity,
                        intensity_unit=intensity_unit,name='Emanuel-type')
    impf.paa = np.ones(intensity.shape)
    impf.mdd = v_temp
    return impf

def get_emanuel_vals(intensity,v_thresh=20, v_half=60, scale=1e-3,power=3):
    """Get the Emanuel-type impact function values for a given intensity array"""

    #Check whether the input parameters are valid
    if v_half <= v_thresh:
        raise ValueError('Shape parameters out of range: v_half <= v_thresh.')
    if v_thresh < 0 or v_half < 0:
        raise ValueError('Negative shape parameter.')
    if scale > 1 or scale <= 0:
        raise ValueError('Scale parameter out of range.')

    #Calculate the impact function values
    v_temp = (intensity - v_thresh) / (v_half - v_thresh)
    v_temp[v_temp < 0] = 0
    v_temp = v_temp**power / (1 + v_temp**power)
    v_temp *= scale
    return v_temp


####################### Plotting functions ###################################

def plot_canton(ax,canton='Zürich',edgecolor = 'black',facecolor = "none",
                lakes=True,ch_border=None,zorder=0.5,lakeEdgeColor='none',
                lakeFaceColor='lightblue',union=False,**kwargs):
    """Plots cantonal borders on a catropy axis.

    Args:
        ax (axes): cartopy axis
        canton (str, optional): canton(s) name. Defaults to 'Zürich'.
        edgecolor (str, optional): Edgecolor. Defaults to 'black'.
        facecolor (str, optional): Facecolor. Defaults to "none".
        lakes (bool, optional): Whether to plot lakes. Defaults to True.
        ch_border (str, optional): color of Swiss border. Defaults to None.
        zorder (float, optional): Zorder. Defaults to 0.5.
        lakeEdgeColor (str, optional): Edgecolors of lakes. Defaults to 'none'.
        lakeFaceColor (str, optional): Facecolor of lakes. Defaults to 'lightblue'.
        union (bool, optional): Whether to unionze polygons of multiple cantons.
            Defaults to False.
    """
    reader = shpreader.Reader(f"{app_dir}/data/TLM/swissTLMRegio_KANTONSGEBIET_LV95.shp")

    if canton=='all':
        sel_cantons = [place for place in reader.records() if
                       place.attributes["OBJEKTART"]=='Kanton' and
                       place.attributes["ICC"]=='CH']
        for sel_canton in sel_cantons:
            shape_feature = cf.ShapelyFeature([sel_canton.geometry],
                                               ccrs.epsg(2056), edgecolor=edgecolor,
                                               facecolor = facecolor,**kwargs)
            ax.add_feature(shape_feature,zorder=zorder)
    elif type(canton)==list:
        sel_cantons = [place for place in reader.records() if
                       place.attributes["NAME"] in canton]
        if union:
            union_geom = unary_union([sel_canton.geometry for sel_canton in sel_cantons])
            shape_feature = cf.ShapelyFeature([union_geom], ccrs.epsg(2056),
                                              edgecolor=edgecolor, facecolor=facecolor,
                                               **kwargs)
            ax.add_feature(shape_feature, zorder=zorder)
        else:
            for sel_canton in sel_cantons:
                shape_feature = cf.ShapelyFeature([sel_canton.geometry],
                                                ccrs.epsg(2056), edgecolor=edgecolor,
                                                facecolor = facecolor,**kwargs)
                ax.add_feature(shape_feature,zorder=zorder)
    elif type(canton)==str:
        sel_canton = [place for place in reader.records() if
                      place.attributes["NAME"]==canton][0]
        shape_feature = cf.ShapelyFeature([sel_canton.geometry],
                                           ccrs.epsg(2056), edgecolor=edgecolor,
                                           facecolor = facecolor,**kwargs)
        ax.add_feature(shape_feature)

    # add lake
    if lakes:
        add_lakes(ax,facecolor=lakeFaceColor,edgecolor=lakeEdgeColor,zorder=zorder)

    if ch_border:

        reader3 = shpreader.Reader(f"{app_dir}/data/TLM/swissTLMRegio_LANDESGEBIET_LV95.shp")
        sel_ctry = [place for place in reader3.records() if
                    place.attributes["ICC"]=='CH'][0]
        shape_feature3 = cf.ShapelyFeature([sel_ctry.geometry],
                                           ccrs.epsg(2056), edgecolor=ch_border,
                                           facecolor = "none")
        ax.add_feature(shape_feature3,zorder = zorder-1)
        shape_feature4 = cf.ShapelyFeature([sel_ctry.geometry],
                                           ccrs.epsg(2056), edgecolor='None',
                                           facecolor = 'white')
        ax.add_feature(shape_feature4,zorder=0)

def add_lakes(ax,facecolor='lightblue',edgecolor='none',zorder=0.5,
              crs=ccrs.epsg(2056),min_size=1e7,**kwargs):
    reader2 = shpreader.Reader(f"{app_dir}/data/TLM/swissTLMRegio_Lake.shp")
    geometry = reader2.geometries()
    geometry = np.array([g for g in geometry])
    lakesize = np.array([a.area for a in reader2.geometries()])
    geometry = geometry[lakesize>min_size]
    shape_feature2 = cf.ShapelyFeature(geometry,crs, edgecolor=edgecolor,
                                        facecolor = facecolor,**kwargs)
    ax.add_feature(shape_feature2,zorder=zorder)#0.5,2


def plot_nc(nc,ax=None,fillna='none',extent = None,title='',discrete='none',vmax=None,
            vmin=None,borders=True,cbar_lbl='',pl_type='',crs='default',canton=None,
            logScale=False,cbar_horizontal=False,extend=None,cbar=True,return_plot=False,
            border_color='black',**kwargs):
    """
     Parameters
    ----------
    nc : xr.DataArray
        with 1 timestep only
    """


    if crs == 'default': #PlateCaree()
        transform = ccrs.PlateCarree()
        x_dim = 'lon'
        y_dim = 'lat'
        if 'clat' in nc.coords:
            nc = nc.rename({'clat':'lat','clon':'lon'})
    elif crs=='EPSG:2056':
        transform = ccrs.epsg(2056)
        x_dim = 'chx'
        y_dim = 'chy'
    elif crs=='EPSG:21781':
        transform = ccrs.epsg(21781)
        x_dim = 'chx'
        y_dim = 'chy'
    elif crs == "EPSG:3857":
        transform = ccrs.epsg(3857)
        x_dim = 'x_merc'
        y_dim = 'y_merc'
    elif type(crs) == ccrs.AlbersEqualArea or type(crs) == ccrs.RotatedPole: #crs given by rxr object
        transform = crs #nc.rio.crs
        x_dim = 'x'
        y_dim = 'y'

    if not fillna=='none':
        nc = nc.fillna(fillna)
    if not discrete=='none':
        nc = nc>discrete
    if not ax:
        fig,ax = plt.subplots(1,1,subplot_kw={'projection':transform})
    if extent: #
        ax.set_extent(extent,crs=transform)
        # lon_min, lon_max, lat_min, lat_max = extent
        # lon_cond = np.logical_and(nc.lon >= lon_min, nc.lon <= lon_max)
        # lat_cond = np.logical_and(nc.lat >= lat_min, nc.lat <= lat_max)
        # nc = nc.where(np.logical_and(lat_cond,lon_cond),drop=True)

    if logScale:
        vmin = vmin if vmin else nc.min().values
        vmax = vmax if vmax else nc.max().values
        vmin = max(1,vmin) #avoid log(0)
        vmax = max(1,vmax) #avoid empty norm
        norm = colors.LogNorm(vmin=vmin, vmax=vmax)
        kwargs['norm'] = norm
        vmin = None; vmax = None
    else:
        norm = None

    if pl_type=='contour':
        plot = ax.contour(nc[x_dim],nc[y_dim],nc,transform=transform,
                          extend=extend,**kwargs)
    elif pl_type=='contourf':
        if nc.ndim == 2:
            plot = ax.contourf(nc[x_dim],nc[y_dim],nc,transform=transform,
                            extend=extend,**kwargs)
        elif nc.ndim == 1:
            plot = ax.tricontourf(nc[x_dim],nc[y_dim],nc,transform=transform,
                            extend=extend,**kwargs)
    elif pl_type=='bool_field':
        #create bool colormap
        if 'cmap' in kwargs:
            cmap = colors.ListedColormap(['white',kwargs['cmap']])
            # cmap = plt.cm.get_cmap(kwargs['cmap']).copy()
            cmap.set_under('white',alpha=0)
            kwargs['cmap'] = cmap
        if not nc.max()==0:
            plot = ax.pcolormesh(nc[x_dim],nc[y_dim],nc,vmax=vmax,shading='auto',
                                 transform=transform,vmin=0.5,**kwargs)
    else:
        plot = ax.pcolormesh(nc[x_dim],nc[y_dim],nc,vmax=vmax,vmin=vmin,
                             transform=transform,shading='auto',**kwargs)
    if cbar:
        add_cbar(ax,plot,cbar_lbl,extend=extend,horizontal=cbar_horizontal)

    if borders:
        ax.add_feature(cf.BORDERS,edgecolor=border_color)
    if title:
        try:
            ax.set_title(title) #+nc.name+nc.time)
        except:
            ax.set_title(title+nc.name)
    if canton:
        plot_canton(ax,canton=canton)


    # axis.set_title("\n".join(wrap(tit)))
    # if fontsize:
        # cbar.ax.tick_params(labelsize=fontsize)
        # cbar.ax.yaxis.get_offset_text().set_fontsize(fontsize)
        # for item in [axis.title, cbar.ax.xaxis.label, cbar.ax.yaxis.label]:
            # item.set_fontsize(fontsize)
    # else:
        # plt.colorbar(plot,ax=ax,shrink = cbar_shrink)
    if return_plot:
        return ax, plot
    else:
        return ax

def add_cbar(ax,plot,cbar_lbl='',extend=None,horizontal=False,pad=0.1,**kwgs):
        if horizontal:
            cbax = make_axes_locatable(ax).append_axes(
                'bottom', size="6.5%", pad=pad, axes_class=plt.Axes)
            cbar = plt.colorbar(plot, cax=cbax, orientation='horizontal',
                                extend=extend,**kwgs)
        else:
            cbax = make_axes_locatable(ax).append_axes(
                'right', size="6.5%", pad=pad, axes_class=plt.Axes)
            cbar = plt.colorbar(plot, cax=cbax, orientation='vertical',
                                extend=extend,**kwgs)
        cbar.set_label(cbar_lbl)



#Plotting exposure with more flexibility than the climada function
def plot_exp(exp,ax,cmap=None,n_levels=5,**kwargs):
    """plot climada impact as hexbin"""
    if cmap is None:
        cmap_greys = plt.cm.get_cmap('Greys')
        cmap = colors.ListedColormap(cmap_greys(np.linspace(0.2, 0.8, n_levels)))
        cmap.set_under('white',alpha=0)
        cmap.set_over('black')


    indices = exp.gdf.value>0
    c = ax.hexbin(exp.longitude[indices],exp.latitude[indices],exp.gdf.value[indices],
                  reduce_C_function=np.sum,transform=exp.crs,cmap=cmap,**kwargs)


    return c


##################### Shiny / Ipyleaflet functions ###########################
def get_colorbar_data(mappable,label=""):

        fig_colorbar, cax = plt.subplots(figsize=(0.5, 4), facecolor='white')
        plt.colorbar(mappable, cax=cax, label=label)
        buf_colorbar = io.BytesIO()
        fig_colorbar.savefig(buf_colorbar, format='png', bbox_inches='tight',
                            pad_inches=0.1, dpi=100, transparent=True)
        plt.close(fig_colorbar)
        buf_colorbar.seek(0)
        return buf_colorbar

def add_colorbar_to_map(map,buf_colorbar, position='bottomright'):

    colorbar_widget_haz = Image(
        value=buf_colorbar.getvalue(),
        format='png',
        width=50,
    )
    colorbar_control_haz = ipyl.WidgetControl(
        widget=colorbar_widget_haz,
        position=position
    )
    map.add_control(colorbar_control_haz)