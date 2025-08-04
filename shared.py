from pathlib import Path
import xarray as xr
import numpy as np
import geopandas as gpd
import cartopy.crs as ccrs
import pyproj

from climada.hazard import Hazard
from climada.entity import Exposures

import pandas as pd

app_dir = Path(__file__).parent

ch_ext = (2485015, 2837016, 1075215, 1299782) #EPSG:2056

#Load hazard data
path = f"{app_dir}/data/MESHS_data_2021.nc"
haz_nc = xr.open_dataset(path)
# Create new variable 'sel_canton' with same dimensions as MZC but filled with zeros
haz_nc['sel_canton'] = xr.zeros_like(haz_nc.MZC)

# Create transformer from WGS84 (lat/lon) to EPSG:3857 (Web Mercator)
transformer = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:3857", always_xy=True)
# Transform the lat/lon meshgrid to x_merc, y_merc
x_merc, y_merc = transformer.transform(haz_nc.lon.values, haz_nc.lat.values)
# Add as new coordinates to the dataset
haz_nc = haz_nc.assign_coords({"x_merc": (("chy", "chx"), x_merc),
                              "y_merc": (("chy", "chx"), y_merc)})
haz_nc = haz_nc.sel(chx=slice(ch_ext[0], ch_ext[1]),
                    chy=slice(ch_ext[2], ch_ext[3]))

#Create climada hazard object
# One-liner version with sc package: haz = sc.hazard_from_radar(path, varname="MESHS")
coord_vars = dict(event="time",longitude='lon',latitude='lat')
haz = Hazard.from_xarray_raster(haz_nc,'HL',"mm",intensity="MZC",
                                    coordinate_vars=coord_vars, crs='EPSG:4326')
haz.event_name = event_name = haz_nc["time"].dt.strftime("ev_%Y-%m-%d").values
n_ev = haz_nc["time"].size
n_years = haz_nc["time"].dt.year.max().values-haz_nc["time"].dt.year.min().values + 1
haz.frequency = np.ones(n_ev)/n_years

# create layer with selected cantons
cantons = gpd.read_file(
    f"{app_dir}/data/TLM/swissTLMRegio_KANTONSGEBIET_LV95.shp"
    ).to_crs(epsg=2056)
chx_mesh,chy_mesh = np.meshgrid(haz_nc.chx.values,haz_nc.chy.values)
gdf = gpd.GeoDataFrame(
    geometry=gpd.points_from_xy(chx_mesh.flatten(),chy_mesh.flatten()),
    crs=ccrs.epsg(2056)
    )

#Select the gridpoints (chx, chy) within the selected canton zürich
canton_list = ['Zürich','Uri','Genève','Schaffhausen']
canton_list_EN = ['Zurich','Uri','Geneva','Schaffhausen']
color_list = ['blue','green','lightblue','lightgreen']
for canton in canton_list:
    gdf_zh = gpd.sjoin(gdf,cantons[cantons.NAME==canton],predicate='within')
    gdf[f'in_{canton}'] = gdf.index.isin(gdf_zh.index)
    in_canton_2d = np.reshape(gdf[f'in_{canton}'].values,chx_mesh.shape)
    haz_nc[f'in_{canton}'] = xr.DataArray(in_canton_2d,dims=['chy','chx'])


#Load initial exposure data
df = pd.read_csv(f'{app_dir}/data/n_buildings_gridded.csv',sep=';').rename(
    columns={'GTOT':'value'}
    )
gdf_ch = gpd.GeoDataFrame(
    df,
    geometry = gpd.points_from_xy(df['KoordinateOst'],df['KoordinateNord'],
                                  crs = 'EPSG:2056')
    )

exp_ch_init = Exposures(gdf_ch.to_crs(epsg=4326))
exp_ch_init.gdf['impf_'] = np.full_like(exp_ch_init.gdf.shape[0], 1)


