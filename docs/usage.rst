..
    This file is part of Python cube4health package.
    Copyright (C) 2025 HARMONIZE/INPE.

    This program is free software: you can redistribute it and/or modify
    it under the terms of the GNU General Public License as published by
    the Free Software Foundation, either version 3 of the License, or
    (at your option) any later version.

    This program is distributed in the hope that it will be useful,
    but WITHOUT ANY WARRANTY; without even the implied warranty of
    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
    GNU General Public License for more details.

    You should have received a copy of the GNU General Public License
    along with this program. If not, see <https://www.gnu.org/licenses/gpl-3.0.html>.


Usage
=====

Running the cube4health package in the Command Line
---------------------------------------------------

The ``cube4health`` package installs a command line tool with the same name ``cube4health`` that allows processing and publishing health, climate, and drone data produced in the 
context of the Earth Observation Data Cube tuned for Health Response Systems (EODCtHRS) component of the HARMONIZE project. Important to know that the publishing process is based on 
predefined protocols and additional services such as BDC-STAC, Geoserver, and Titiler. Please see the documentation available on the  `HARMONIZE Brazil GitHub page <https://harmonize-brazil.github.io/infrastructure/deploy-locally.html>`_.


If you want to know the cube4health version, use the option ``--version`` as in::

    cube4health --version


Each type of data has your specific module (subpackage) for processing and publishing, try (``eddpr`` - drone, ``ehipr`` - health, and ``eclimpr`` - climate) to see parameter requirements::

    cube4health run --module eddpr -h

    
    usage: run --module eddpr [-h] --server_type {localhost,remote} --root_path ROOT_PATH --data_path_output
                          DATA_PATH_OUTPUT --publish_data {True,False}

    Convert raw images and mosaics to Cloud Optimized GeoTIFF (COG) and create JSON files to build catalogs using
    SpatioTemporal Asset Catalog (STAC) specification

    required arguments:
    --server_type {localhost,remote}
                            Required server target type localhost or remote
    --root_path ROOT_PATH
                            Required path to raw and mosaic images from drone. Example /home/user/Desktop/HARMONIZE-
                            Br_Project/src/FieldWorkCampaigns
    --data_path_output DATA_PATH_OUTPUT
                            Required path to save Cloud Optimized GeoTIFF (COG) files. Example /home/user/Docker-
                            Compose/geoserver/data
    --publish_data {True,False}
                            Required parameter to specify a supplementary processing step for automatically publishing
                            data via the BDC STAC service and Geoserver. Note: Additional parameters will be requested
                            after data processing.

    optional arguments:
    -h                    show this help message and exit


This is an example of using the ``eddpr`` module to process and publish data at localhost::

    cube4health run --module eddpr  --server_type localhost --root_path /home/user/Desktop/HARMONIZE-Br_Project/src/FieldWorkCampaigns --data_path_output /home/user/Docker-Compose/geoserver/data  --publish_data True

**Obs.:** the of processing drone data is based on the `Harmonize protocol <https://docs.google.com/document/d/1pZ_yBBRXJBnyq6wTk4bMXDYmdHe-aP1BHejxg4-wc4U/edit?usp=sharing>`_  that shows how to provide images and auxiliary information from fieldwork campaigns available in the folder especified through the  ``--root_path`` option. The creation of images or mosaics collections depends on templates files in JSON format for each device (e.g. Phantom 3 Advanced, Mavic 3M, Mavic 3 Enterprise), type (scene, mosaic or thermal) and flight height. 



Climate indicators with the ``eclimpr`` module
----------------------------------------------

The ``eclimpr`` module is organized in subcommands, one for each stage of the workflow. Use ``-h`` to list them, and ``<subcommand> -h`` to see the parameters of each one::

    cube4health run --module eclimpr -h

    usage: run --module eclimpr [-h] <subcommand> ... 

    Download, process and publish climate indicators (ERA5-Land and CPTEC/INPE) aggregated by epidemiological week or month.

    positional arguments: 
    <subcommand> 
        download-era5land  Download ERA5-Land daily statistics through the CDS API
        download-cptec     Download SAMeT (temperature) or MERGE (precipitation) from CPTEC/INPE
        download-zenodo    Download NetCDF files from a Zenodo record
        process-shapefile  Standardize a study-area shapefile
        process-indicator  Process a climate indicator by epidemiological week or month
        publish-db         Insert vector indicators (GeoJSON) into PostgreSQL/PostGIS
        publish-geoserver  Publish vector indicators (PostGIS table) on GeoServer
        publish-stac       Create the STAC collection for vector or raster indicators

    options:
    -h, --help           show this help message and exit


    

Available subcommands: ``download-era5land``, ``download-cptec``, ``download-zenodo``, ``shapefile``, ``process-indicator``, ``publish-db``, ``publish-geoserver`` and ``publish-stac``.

    cube4health run --module eclimpr process-indicator -h

Download daily aggregated ERA5-Land indicators for Latin America, produced by `Raphael Saldanha <https://rfsaldanha.github.io/data-projects/era5land-daily-latin-america.html>`_ for one variable from Zenodo.::

    cube4health run --module eclimpr download-zenodo -h

    cube4health run --module eclimpr download-zenodo \
    --output_dir /user/Download/data_era5 \
    --folder_name temperature \
    --file_list 2m_temperature_2024-09-01_2024-09-30_day_mean.nc \
                2m_temperature_2024-10-01_2024-10-31_day_mean.nc \
                2m_temperature_2024-11-01_2024-11-30_day_mean.nc \
                2m_temperature_2024-12-01_2024-12-31_day_mean.nc \ \
    --zenodo_record_url https://zenodo.org/records/15741854

Download SAMeT mean temperature from CPTEC/INPE::

    cube4health run --module eclimpr download-cptec -h

    # SAMeT: daily mean temperature
    cube4health run --module eclimpr download-cptec \
    --output_dir /user/Download/data_cptec \
    --folder_name temperature \
    --product SAMeT \
    --period 2024-09-01 2024-12-31 \
    --aggregation mean


Process maximum temperature by epidemiological week and by month, using the built-in Northeast study area (``north`` and ``northeast`` are available) and a year range::

    cube4health run --module eclimpr process-indicator \
    --type_indicator temp_era5land \
    --spatial_aggregation epiweek month \
    --main_dir /user/Download/data_era5/temperature/max \
    --output_dir /user/Download/data/indicators \
    --folder_name NE \
    --shapefile_path northeast \
    --variable_name 2m_temperature \
    --years 2024-2025 \
    --aggregation_type max

Relative humidity requires two variables (mean temperature and dewpoint)::

    cube4health run --module eclimpr process-indicator \
    --type_indicator humidity_era5land \
    --spatial_aggregation epiweek month \
    --main_dir /user/Download/data_era5/temperature/mean \
    --output_dir /user/Download/data/indicators \
    --folder_name NO \
    --shapefile_path north \
    --variable_name 2m_temperature 2m_dewpoint_temperature \
    --years 2024-2025

For CPTEC/INPE data, only temperature (``temp_cptec``) and precipitation (``precip_cptec``) type indicators are available.

cube4health run --module eclimpr process-indicator \
    --type_indicator precip_cptec \
    --spatial_aggregation epiweek month \
    --main_dir /user/Download/data_cptec/precipitation \
    --output_dir /user/Download/data/indicators \
    --folder_name NE \
    --shapefile_path northeast \
    --variable_name rdp \
    --years 2024-2025 \
    --aggregation_type all


**Obs.:** use ``-h`` instead of ``--help`` right after ``--module eclimpr``, because ``--help`` at that position is handled by the main ``cube4health run`` command.