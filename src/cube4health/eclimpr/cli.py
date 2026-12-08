#
# This file is part of EODCtHRS Climate Indicator PRocessing (eclimpr).
# Copyright (C) 2025 HARMONIZE/INPE.
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program. If not, see <https://www.gnu.org/licenses/gpl-3.0.html>.
#

"""Command line interface for the eclimpr module.

Usage (through the cube4health entry point)::

    cube4health run --module eclimpr -h
    cube4health run --module eclimpr <subcommand> -h

Subcommands:
    download-era5land  Download ERA5-Land daily statistics (CDS API)
    download-cptec     Download SAMeT/MERGE data from the CPTEC/INPE FTP
    download-zenodo    Download NetCDF files from a Zenodo record
    process-shapefile  Standardize a study-area shapefile (own file or geobr)
    process-indicator  Process a climate indicator (epiweek or month)
    publish-db         Insert vector indicators (GeoJSON) into PostgreSQL/PostGIS
    publish-geoserver  Publish vector indicators (PostGIS table) on GeoServer
    publish-stac       Create the STAC collection (vector or raster)
 publish-stac in sequence

Heavy dependencies (GDAL, rasterio, xarray, cdsapi...) are imported only
inside each handler, so ``-h`` stays fast and does not require them.
"""

import json
import os
import sys
from argparse import ArgumentParser, HelpFormatter, SUPPRESS, _SubParsersAction

# Removed from docstring:
#    publish            Run publish-db -> publish-geoserver -> 
#    pipeline           Run a sequence of the steps above from a JSON file

# ---------------------------
#  Constants
# ---------------------------
INDICATORS = (
    "temp_era5land",
    "precip_era5land",
    "anomaly_era5land",
    "humidity_era5land",
    "temp_cptec",
    "precip_cptec",
)
TEMPORAL_UNITS = ("epiweek", "month")
AGGREGATIONS = ("max", "min", "mean", "all")
ERA5_STATS = ("daily_mean", "daily_maximum", "daily_minimum")

# Environment variables used to avoid interactive prompts (cron, CI, servers)
ENV_CDS_TOKEN = "CDSAPI_KEY"
ENV_DB_PASSWORD = "CUBE4HEALTH_DB_PASSWORD"
ENV_GS_PASSWORD = "CUBE4HEALTH_GEOSERVER_PASSWORD"
ENV_SSH_USER = "CUBE4HEALTH_SSH_USER"
ENV_SSH_PASSWORD = "CUBE4HEALTH_SSH_PASSWORD"

# Options that take an explicit True/False value (not store_true flags)
#BOOL_VALUE_OPTIONS = {"stac_is_public"}


# ---------------------------
#  Parser helpers
# ---------------------------
class CustomArgumentParser(ArgumentParser):
    """Same behavior adopted in eddpr: print error + help and exit(2)."""

    def error(self, message):
        sys.stderr.write(f"Error: {message}\n\n")
        self.print_help(sys.stderr)
        sys.exit(2)

class SubcommandHelpFormatter(HelpFormatter):
    """Aligns the subcommands with the actual indentation, so that the description stays on the same line. Space between subcommand and description."""

    def __init__(self, prog):
        super().__init__(prog, max_help_position=30) #space between subcommand and description

    def add_argument(self, action):
        if isinstance(action, _SubParsersAction):
            self._indent()
            for sub in action._get_subactions():
                length = len(self._format_action_invocation(sub)) + self._current_indent
                self._action_max_length = max(self._action_max_length, length)
            self._dedent()
        super().add_argument(action)

def _existing_dir(parser):
    def check(arg):
        if not os.path.isdir(arg):
            parser.error(f"The directory {arg} does not exist!")
        return arg
    return check


def _existing_file(parser):
    def check(arg):
        if not os.path.isfile(arg):
            parser.error(f"The file {arg} does not exist!")
        return arg
    return check


BUILTIN_ROIS = ("north", "northeast")


def _shapefile_or_builtin(parser):
    """Accept a shapefile path or the name of a study area shipped with the package
    (eclimpr/shp_malhas/<name>/<name>.shp), as done in the scripts with importlib.resources."""
    def check(arg):
        if arg in BUILTIN_ROIS:
            import importlib.resources as resources
            return str(resources.files(f"cube4health.eclimpr.shp_malhas.{arg}").joinpath(f"{arg}.shp"))
        if not os.path.isfile(arg):
            parser.error(f"The file {arg} does not exist! Use a valid path or one of: {', '.join(BUILTIN_ROIS)}.")
        return arg
    return check


def _years(parser):
    """Accept single years (2020) or inclusive ranges (2010-2025)."""
    def check(arg):
        try:
            if "-" in arg:
                start, end = (int(x) for x in arg.split("-", 1))
                if start > end:
                    parser.error(f"Invalid year range {arg}: start is after end.")
                return list(range(start, end + 1))
            return [int(arg)]
        except ValueError:
            parser.error(f"Invalid year '{arg}'. Use 2020 or 2010-2025.")
    return check


def _flatten_years(values):
    return sorted({y for chunk in values for y in chunk})


def _json_dict(parser):
    def check(arg):
        try:
            value = json.loads(arg)
        except json.JSONDecodeError as err:
            parser.error(f"Invalid JSON '{arg}': {err}")
        if not isinstance(value, dict):
            parser.error("Expected a JSON object, e.g. '{\"code_muni\": \"CD_MUN\"}'")
        return value
    return check


def _new_subparser(subparsers, name, help_text, description=None):
    sub = subparsers.add_parser(name, help=help_text, description=description or help_text, add_help=False,
                                formatter_class=SubcommandHelpFormatter)
    sub.required_group = sub.add_argument_group("required arguments")
    sub.optional_group = sub.add_argument_group("optional arguments")
    sub.optional_group.add_argument("-h", "--help", action="help", default=SUPPRESS, help="show this help message and exit")
    return sub

def _drop_none(**kwargs):
    """Remove None values so the library defaults are preserved."""
    return {k: v for k, v in kwargs.items() if v is not None}


def _load_credentials_from_env():
    """Fill cube4health.config with credentials from environment variables.

    The edpu/eclimpr code only calls getpass/input when the value in config is None,
    so this keeps the interactive behavior when the variables are not set.
    """
    from .. import config

    if os.environ.get(ENV_DB_PASSWORD):
        config.db_passwd = os.environ[ENV_DB_PASSWORD]
    if os.environ.get(ENV_GS_PASSWORD):
        config.geoserver_passwd = os.environ[ENV_GS_PASSWORD]
    if os.environ.get(ENV_SSH_USER) and os.environ.get(ENV_SSH_PASSWORD):
        config.ssh_username = os.environ[ENV_SSH_USER]
        config.ssh_passwd = os.environ[ENV_SSH_PASSWORD]


# ---------------------------
#  Handlers (lazy imports)
# ---------------------------
def _run_download_era5land(args):
    from .download_era5land_data import get_data_era5land

    # get_data_era5land handles only variables with a daily statistic (e.g. temperature)
    unsupported = [v for v in args.var if "precipitation" in v.lower()]
    if unsupported:
        raise SystemExit(
            f"Error: {', '.join(unsupported)} is not supported by download-era5land (no daily statistic). "
            "Use download-zenodo (ERA5-Land daily precipitation) or download-cptec --product MERGE."
        )

    token = args.token or os.environ.get(ENV_CDS_TOKEN)
    if not token:
        raise SystemExit(f"Error: provide --token or set the {ENV_CDS_TOKEN} environment variable.")
    stats = list(ERA5_STATS) if "all" in args.stat else args.stat
    jobs = [(var, stat) for var in args.var for stat in stats]
    for i, (var, stat) in enumerate(jobs, start=1):
        print(f"\n[era5land {i}/{len(jobs)}] {var} / {stat}")
        get_data_era5land(**_drop_none(
            output_dir=args.output_dir,
            period=args.period,
            token=token,
            var=var,
            stat=stat,
            area=args.area,
        ))


def _run_download_cptec(args):
    from .download_cptec_ftp_data import get_data_ftp_cptec

    get_data_ftp_cptec(
        output_dir=args.output_dir,
        folder_name=args.folder_name,
        product=args.product,
        period=args.period,
        aggregation="all" if "all" in args.aggregation else (
            args.aggregation[0] if len(args.aggregation) == 1 else args.aggregation),
    )

def _zenodo_file_list(values):
    """A single .csv/.txt value is a file with one name per line; anything else is a list of names."""
    if len(values) == 1 and values[0].lower().endswith((".csv", ".txt")):
        if not os.path.isfile(values[0]):
            raise SystemExit(f"Error: the file {values[0]} does not exist!")
        return values[0]
    return list(values)


def _run_download_zenodo(args):
    from .download_era5land_data import get_data_zenodo

    get_data_zenodo(
        output_dir=args.output_dir,
        folder_name=args.folder_name,
        file_list=_zenodo_file_list(args.file_list),
        zenodo_record_url=args.zenodo_record_url,
    )


def _run_process_shapefile(args):
    from .process_shapefile import processed_shapefile

    own = args.shapefile_path is not None
    if own and args.list_columns is None:
        raise SystemExit("Error: --list_columns is required when --shapefile_path is given.")
    if not own and args.geobr_scope == "municipality" and args.cod_mun is None:
        raise SystemExit("Error: --cod_mun is required for --geobr_scope municipality.")
    if not own and args.geobr_scope == "state" and args.uf_name is None:
        raise SystemExit("Error: --uf_name is required for --geobr_scope state.")

    processed_shapefile(**_drop_none(
        main_dir=args.main_dir,
        own_shapefile=own,
        shapefile_path=args.shapefile_path,
        list_columns=args.list_columns,
        cod_mun=args.cod_mun,
        uf_name=args.uf_name,
        geobr_scope=args.geobr_scope,
        geobr_year=args.geobr_year,
    ))


def _run_process_indicator(args):
    from .process_climate_indicator import process_climate_indicator

    # humidity_era5land needs two variables (temperature and dewpoint); the others need one
    if args.type_indicator == "humidity_era5land":
        if len(args.variable_name) != 2:
            raise SystemExit("Error: humidity_era5land requires two variables, e.g. "
                             "--variable_name 2m_temperature 2m_dewpoint_temperature")
        variable_name = list(args.variable_name)
    else:
        if len(args.variable_name) != 1:
            raise SystemExit(f"Error: {args.type_indicator} accepts a single --variable_name.")
        variable_name = args.variable_name[0]

    # Parameters accepted only by some indicators
    extra = {}
    if args.type_indicator == "anomaly_era5land":
        extra = _drop_none(
            conventional_stations_file=args.conventional_stations_file,
            climatological_normals_file=args.climatological_normals_file,
        )
    elif args.conventional_stations_file or args.climatological_normals_file:
        print("Warning: station/normals files are used only by anomaly_era5land and will be ignored.")

    if args.type_indicator in ("anomaly_era5land", "humidity_era5land") and args.aggregation_type:
        print(f"Warning: --aggregation_type is ignored by {args.type_indicator}.")

    years = _flatten_years(args.years)
    units = list(dict.fromkeys(args.spatial_aggregation))  # keep order, drop duplicates

    for i, unit in enumerate(units, start=1):
        is_epiweek = unit == "epiweek"
        if args.interval_file_path and not is_epiweek:
            print("Warning: --interval_file_path is used only with epiweek and will be ignored for month.")
        if len(units) > 1:
            print(f"\n[process-indicator {i}/{len(units)}] {args.type_indicator} / {unit}")

        process_climate_indicator(
            type_indicator=args.type_indicator,
            spatial_aggregation=unit,
            main_dir=args.main_dir,
            output_dir=args.output_dir,
            folder_name=args.folder_name,
            shapefile_path=args.shapefile_path,
            variable_name=variable_name,
            years=years,
            color_png_file=args.color_png_file,
            aggregation_type=args.aggregation_type or "max",
            interval_file_path=args.interval_file_path if is_epiweek else None,
            provide_interval=bool(args.interval_file_path) and is_epiweek,
            **extra,
        )


#PUBLISH_STEPS = ("db", "geoserver", "stac")


# def _prompt_db_password_once():
#     """Ask the database password only once and share it through cube4health.config.

#     process_climate_postgres (publish-db) does not store the password in config,
#     so without this the user would type it again in the GeoServer step.
#     """
#     import getpass
#     from .. import config

#     if config.db_passwd is None:
#         config.db_passwd = getpass.getpass("Enter password for database user: ")


def _db_kwargs(args):
    return _drop_none(
        geojson_path=args.geojson_path, #era args.files_path,
        name_db=args.name_db,
        table_new_db=args.table_new_db,
        schema_db=args.schema_db,
        host_db=args.host_db,
        port_db=args.port_db,
        user_db=args.user_db,
        overwrite_db=args.overwrite_db,
    )


def _geoserver_kwargs(args):
    return _drop_none(
        files_path=args.files_path,
        name_db=args.name_db,
        schema_db=args.schema_db,
        port_db=args.port_db,
        user_db=args.user_db,
        gs_url=args.gs_url,
        gs_workspace=args.gs_workspace,
        gs_username=args.gs_username,
        gs_style_file=args.gs_style_file,
        hostname=args.hostname,
    )


def _stac_kwargs(args):
    stac_is_public = None if args.stac_is_public is None else args.stac_is_public == "True"
    return _drop_none(
        files_path=args.files_path,
        nginx_path=args.nginx_path,
        stac_service_url=args.stac_service_url,
        stac_is_public=stac_is_public,
        stac_roi=args.stac_roi,
        gs_url=args.gs_url,
        gs_workspace=args.gs_workspace,
        hostname=args.hostname,
    )


def _run_publish_db(args):
    from .utils_bd import process_climate_postgres

    _load_credentials_from_env()
    process_climate_postgres(**_db_kwargs(args))


def _run_publish_geoserver(args):
    from .publish_climate_indicator import publish_climate_indicator_vector_geoserver

    _load_credentials_from_env()
    publish_climate_indicator_vector_geoserver(**_geoserver_kwargs(args))


def _run_publish_stac(args):
    from .publish_climate_indicator import (
        publish_climate_indicator_raster_stac,
        publish_climate_indicator_vector_stac,
    )

    _load_credentials_from_env()
    publish = publish_climate_indicator_vector_stac if args.data_type == "vector" else publish_climate_indicator_raster_stac
    col_id = publish(**_stac_kwargs(args))
    print("STAC collection id:", col_id)


# def _run_publish(args):
#     """Composite publication. Vector: db -> geoserver -> stac. Raster: stac only."""
#     steps = list(args.only) if args.only else list(PUBLISH_STEPS)
#     if args.data_type == "raster":
#         ignored = [s for s in steps if s != "stac"]
#         if ignored:
#             print(f"Warning: raster data is published only in STAC. Ignoring step(s): {', '.join(ignored)}.")
#         steps = ["stac"]

#     needs_db = {"db", "geoserver"} & set(steps)
#     if needs_db and args.name_db is None:
#         raise SystemExit("Error: --name_db is required for the 'db' and 'geoserver' steps.")
#     if "stac" in steps and args.nginx_path is None:
#         raise SystemExit("Error: --nginx_path is required for the 'stac' step.")
#     if "geoserver" in steps and args.host_db and args.hostname and args.host_db != args.hostname:
#         print("Warning: GeoServer connects to the database through --hostname; --host_db is used only in the 'db' step.")

#     _load_credentials_from_env()
#     if needs_db == {"db", "geoserver"}:
#         _prompt_db_password_once()

#     runners = {"db": _run_publish_db, "geoserver": _run_publish_geoserver, "stac": _run_publish_stac}
#     for i, step in enumerate(steps, start=1):
#         print(f"\n[publish {i}/{len(steps)}] {step}")
#         runners[step](args)


# def _step_to_argv(step):
#     """Convert a pipeline step dictionary into an argv list for the subparser."""
#     step = dict(step)
#     argv = [step.pop("step")]
#     for key, value in step.items():
#         flag = f"--{key}"
#         if isinstance(value, bool) and key in BOOL_VALUE_OPTIONS:
#             argv += [flag, str(value)]
#         elif isinstance(value, bool):
#             if value:
#                 argv.append(flag)
#         elif isinstance(value, dict):
#             argv += [flag, json.dumps(value)]
#         elif isinstance(value, (list, tuple)):
#             argv += [flag, *map(str, value)]
#         elif value is not None:
#             argv += [flag, str(value)]
#     return argv


# def _run_pipeline(args, parser):
#     with open(args.config, "r") as f:
#         cfg = json.load(f)

#     steps = cfg.get("steps", [])
#     if not steps:
#         raise SystemExit(f"Error: no 'steps' found in {args.config}.")

#     # Check the step names up front. Each step is parsed only right before it runs,
#     # because directories created by earlier steps (e.g. downloads) may not exist yet.
#     valid = set(parser._subparsers._group_actions[0].choices) - {"pipeline"}
#     for i, step in enumerate(steps, start=1):
#         if step.get("step") not in valid:
#             raise SystemExit(f"Error: step #{i} has an invalid or missing 'step' key. Options: {sorted(valid)}")

#     for i, step in enumerate(steps, start=1):
#         print(f"\n{'-' * 80}\n[{i}/{len(steps)}] {step['step']}\n{'-' * 80}")
#         step_args = parser.parse_args(_step_to_argv(step))
#         step_args.handler(step_args)


# ---------------------------
#  Parser definition
# ---------------------------
def build_parser(prog="eclimpr"):
    parser = CustomArgumentParser(
        prog=prog,
        description="Download, process and publish climate indicators (ERA5-Land and CPTEC/INPE) "
                    "aggregated by epidemiological week or month.",
        add_help=False,
        formatter_class=SubcommandHelpFormatter,
    )
    parser.add_argument("-h", "--help", action="help", default=SUPPRESS, help="show this help message and exit")
    subparsers = parser.add_subparsers(dest="command", metavar="<subcommand>", parser_class=CustomArgumentParser)
    subparsers.required = True

    # download-era5land 
    # ---------------------------
    sub = _new_subparser(subparsers, "download-era5land", "Download ERA5-Land daily statistics through the CDS API")
    req, opt = sub.required_group, sub.optional_group
    req.add_argument("--output_dir", required=True, type=_existing_dir(sub), help="Directory to store the files.")
    req.add_argument("--period", required=True, nargs=2, metavar=("START", "END"), help="Period as YYYY-MM YYYY-MM.")
    req.add_argument("--var", required=True, nargs="+",
                     help="One or more variables, e.g. 2m_temperature 2m_dewpoint_temperature. "
                          "Precipitation is not supported: use download-zenodo or download-cptec.")
    req.add_argument("--stat", required=True, nargs="+", choices=ERA5_STATS + ("all",),
                     help="One or more daily statistics, or 'all'. Each var x stat combination is downloaded.")
    opt.add_argument("--token", help=f"CDS API key. If omitted, uses the {ENV_CDS_TOKEN} environment variable.")
    opt.add_argument("--area", nargs=4, type=float, metavar=("N", "W", "S", "E"), help="Bounding box. Default: Brazil.")
    sub.set_defaults(handler=_run_download_era5land)

    # download-cptec 
    # ---------------------------
    sub = _new_subparser(subparsers, "download-cptec", "Download SAMeT (temperature) or MERGE (precipitation) from CPTEC/INPE")
    req, opt = sub.required_group, sub.optional_group
    req.add_argument("--output_dir", required=True, type=_existing_dir(sub), help="Directory to store the files.")
    req.add_argument("--folder_name", required=True, help="Subfolder created inside output_dir.")
    req.add_argument("--product", required=True, choices=("SAMeT", "MERGE"), help="CPTEC product.")
    req.add_argument("--period", required=True, nargs=2, metavar=("START", "END"), help="Period as YYYY-MM-DD YYYY-MM-DD.")
    opt.add_argument("--aggregation", nargs="+", default=["all"], choices=AGGREGATIONS,
                     help="SAMeT only. One or more of max min mean, or all. Default: all.")
    sub.set_defaults(handler=_run_download_cptec)

    # download-zenodo 
    # ---------------------------
    sub = _new_subparser(subparsers, "download-zenodo", "Download NetCDF files from a Zenodo record")
    req = sub.required_group
    req.add_argument("--output_dir", required=True, type=_existing_dir(sub), help="Directory to store the files.")
    req.add_argument("--folder_name", required=True, help="Subfolder created inside output_dir.")
    #req.add_argument("--file_list", required=True, type=_existing_file(sub), help="CSV/TXT with one file name per line.")
    req.add_argument("--file_list", required=True, nargs="+",
                     help="One or more file names, or a single CSV/TXT file with one name per line.")
    req.add_argument("--zenodo_record_url", required=True, help="e.g. https://zenodo.org/records/15741854")
    sub.set_defaults(handler=_run_download_zenodo)

    # process-shapefile
    # ----------------------------
    sub = _new_subparser(subparsers, "process-shapefile",
                         "Standardize a study-area shapefile",
                         "Standardize a study-area shapefile. Use --shapefile_path + --list_columns for your own file, "
                         "or --cod_mun / --uf_name to load it from geobr.")
    req, opt = sub.required_group, sub.optional_group
    req.add_argument("--main_dir", required=True, type=_existing_dir(sub), help="Directory to save the processed shapefile.")
    opt.add_argument("--shapefile_path", type=_existing_file(sub), help="Own shapefile (enables own_shapefile mode).")
    opt.add_argument("--list_columns", type=_json_dict(sub),
                     help='JSON mapping, e.g. \'{"code_muni":"CD_MUN","name_muni":"NM_MUN","uf_state":"SIGLA","geometry":"geometry"}\'')
    opt.add_argument("--geobr_scope", default="municipality", choices=("municipality", "state"), help="Default: municipality.")
    opt.add_argument("--cod_mun", type=int, help="7-digit IBGE code (geobr municipality scope).")
    opt.add_argument("--uf_name", help="Two-letter state code (geobr state scope).")
    opt.add_argument("--geobr_year", type=int, default=2022, help="Default: 2022.")
    sub.set_defaults(handler=_run_process_shapefile)

    # process-indicator 
    # ---------------------------
    sub = _new_subparser(subparsers, "process-indicator", "Process a climate indicator by epidemiological week or month")
    req, opt = sub.required_group, sub.optional_group
    req.add_argument("--type_indicator", required=True, choices=INDICATORS, help="Indicator family.")
    req.add_argument("--spatial_aggregation", required=True, nargs="+", choices=TEMPORAL_UNITS,
                     help="Temporal unit(s). Use 'epiweek month' to run both.")
    req.add_argument("--main_dir", required=True, type=_existing_dir(sub),
                     help="Input NetCDF directory. For humidity_era5land it must contain 'temperature' and 'dewpoint' subfolders.")
    req.add_argument("--output_dir", required=True, help="Output directory.")
    req.add_argument("--folder_name", required=True, help="Output subfolder, e.g. northeast.")
    req.add_argument("--shapefile_path", required=True, type=_shapefile_or_builtin(sub),
                     help=f"Study-area shapefile, or a built-in area: {', '.join(BUILTIN_ROIS)}.")
    req.add_argument("--variable_name", required=True, nargs="+",
                     help="Variable in the files, e.g. 2m_temperature, total_precipitation, tmax, rdp. "
                          "humidity_era5land requires two: 2m_temperature 2m_dewpoint_temperature.")
    req.add_argument("--years", required=True, nargs="+", type=_years(sub),
                     help="Years and/or inclusive ranges, e.g. 2010-2025 or 2019 2020 2023.")
    opt.add_argument("--aggregation_type", nargs="+", choices=AGGREGATIONS,
                     help="One or more of max min mean, or all. Default: max. Ignored by anomaly and humidity.")
    opt.add_argument("--color_png_file", type=_existing_file(sub), help="Color table for PNGs. Default: package template.")
    opt.add_argument("--interval_file_path", type=_existing_file(sub), help="Custom epiweek calendar (enables provide_interval).")
    opt.add_argument("--conventional_stations_file", type=_existing_file(sub), help="anomaly_era5land only.")
    opt.add_argument("--climatological_normals_file", type=_existing_file(sub), help="anomaly_era5land only.")
    sub.set_defaults(handler=_run_process_indicator)

    # publish-* 
    # ---------------------------
    cred_note = (f"Passwords are asked interactively unless {ENV_DB_PASSWORD}, {ENV_GS_PASSWORD} "
                 f"(and {ENV_SSH_USER}/{ENV_SSH_PASSWORD} for remote servers) are set.")

    def add_files_path(group, parser):
        group.add_argument("--files_path", required=True, type=_existing_dir(parser),
                           help="Indicator directory (name must include 'epiweek' or 'month' and contain a 'shapefiles' subfolder).")

    def add_db_options(group, required_group, parser, name_db_required=True):
        if name_db_required:
            required_group.add_argument("--name_db", required=True, help="PostgreSQL database name.")
        else:
            group.add_argument("--name_db", help="PostgreSQL database name (required for db/geoserver steps).")
        group.add_argument("--schema_db", help="Default: climate.")
        group.add_argument("--port_db", type=int, help="Default: 5432.")
        group.add_argument("--user_db", help="Default: postgres.")

    def add_insert_options(group):
        group.add_argument("--host_db", help="Database host used for the insertion. Default: localhost.")
        group.add_argument("--table_new_db", help="Table name. Default: last directory of --geojson_path (lowercase).")
        group.add_argument("--overwrite_db", action="store_true", help="Replace existing data instead of appending.")

    def add_gs_options(group, parser, full=True):
        group.add_argument("--gs_url", help="Default: http://localhost:10190/geoserver")
        group.add_argument("--gs_workspace", help="Default: harmonize_climate.")
        if full:
            group.add_argument("--gs_username", help="Default: admin.")
            group.add_argument("--gs_style_file", type=_existing_file(parser), help="Custom SLD style. Default: chosen by indicator name.")

    def add_stac_options(group, nginx_required_group=None):
        target = nginx_required_group or group
        target.add_argument("--nginx_path", required=nginx_required_group is not None,
                            help="Root data path served by nginx (required for the stac step).")
        group.add_argument("--stac_service_url", help="Default: http://localhost:8080")
        group.add_argument("--stac_is_public", choices=("True", "False"), help="Show in HARMONIZE Explorer. Default: True.")
        group.add_argument("--stac_roi", help="Region of interest name. Default: inferred from the folder name.")

    # publish-db
    sub = _new_subparser(subparsers, "publish-db", "Insert vector indicators (GeoJSON) into PostgreSQL/PostGIS", cred_note)
    req, opt = sub.required_group, sub.optional_group
    # add_files_path(req, sub)
    req.add_argument(
        "--geojson_path",
        required=True,
        type=_existing_dir(sub),
        help="Indicator directory containing a 'shapefiles' subfolder with GeoJSON files (name must include 'epiweek' or 'month').",
    )
    add_db_options(opt, req, sub)
    add_insert_options(opt)
    sub.set_defaults(handler=_run_publish_db)

    # publish-geoserver
    sub = _new_subparser(subparsers, "publish-geoserver", "Publish vector indicators (PostGIS table) on GeoServer",
                         "Publish vector indicators on GeoServer. The table must already exist (run publish-db first). " + cred_note)
    req, opt = sub.required_group, sub.optional_group
    add_files_path(req, sub)
    add_db_options(opt, req, sub)
    add_gs_options(opt, sub)
    opt.add_argument("--hostname", help="GeoServer/database host. Default: localhost.")
    sub.set_defaults(handler=_run_publish_geoserver)

    # publish-stac
    #sub = _new_subparser(subparsers, "publish-stac", "Create the STAC collection for vector or raster indicators", cred_note)
    #req, opt = sub.required_group, sub.optional_group
    #req.add_argument("--data_type", required=True, choices=("vector", "raster"), help="Indicator data type.")
    # publish-stac
    sub = _new_subparser(subparsers, "publish-stac", "Create the STAC collection for vector or raster indicators", cred_note)
    req, opt = sub.required_group, sub.optional_group
    opt.add_argument("--data_type", default="vector", choices=("vector", "raster"), help="Indicator data type. Default: vector.")
    add_files_path(req, sub)
    add_stac_options(opt, nginx_required_group=req)
    add_gs_options(opt, sub, full=False)
    opt.add_argument("--hostname", help="Default: localhost.")
    sub.set_defaults(handler=_run_publish_stac)

    # # publish (composite)
    # sub = _new_subparser(subparsers, "publish", "Run publish-db, publish-geoserver and publish-stac in sequence",
    #                      "Vector: db -> geoserver -> stac. Raster: stac only. Use --only to run a subset. " + cred_note)
    # req, opt = sub.required_group, sub.optional_group
    # req.add_argument("--data_type", required=True, choices=("vector", "raster"), help="Indicator data type.")
    # add_files_path(req, sub)
    # opt.add_argument("--only", nargs="+", choices=PUBLISH_STEPS, help="Run only these steps, in the given order.")
    # add_db_options(opt, req, sub, name_db_required=False)
    # add_insert_options(opt)
    # add_gs_options(opt, sub)
    # add_stac_options(opt)
    # opt.add_argument("--hostname", help="GeoServer/STAC/database host. Default: localhost.")
    # sub.set_defaults(handler=_run_publish)

    # # pipeline 
    # # ---------------------------
    # sub = _new_subparser(subparsers, "pipeline", "Run several steps described in a JSON file",
    #                      'Run several steps from a JSON file: {"steps": [{"step": "download-cptec", "output_dir": "...", ...}, ...]}. '
    #                      "Keys are the same option names used by each subcommand.")
    # sub.required_group.add_argument("--config", required=True, type=_existing_file(sub), help="Pipeline JSON file.")
    # sub.set_defaults(handler=None)

    return parser


# ---------------------------
#  Entry point
# ---------------------------
def main(prog_tokens=None, argv=None):
    """Entry point called by cube4health.Cube4Health.run(module='eclimpr').

    :param prog_tokens: tokens used only to build the program name in help messages
                        (e.g. ['run', '--module', 'eclimpr']).
    :param argv: remaining command line arguments (click ctx.args). If None, sys.argv[1:] is used.
    """
    prog = " ".join(map(str, prog_tokens)) if prog_tokens else "eclimpr"
    parser = build_parser(prog=prog)
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)

    # if args.command == "pipeline":
    #     return _run_pipeline(args, parser)
    return args.handler(args)


if __name__ == "__main__":
    sys.exit(main())
