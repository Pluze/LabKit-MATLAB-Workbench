"""Closed-subset MATLAB AST emitter. Targets are selected by the caller."""
from collections import Counter
import keyword
import re
from pathlib import Path
import sys

from miss_hit_core import m_ast as a

from ast_probe import TranslationError, fail, literal_number, literal_text, parse, require_unique_named_options

# Base imports are available in every generated module. Additional target
# namespaces are imported only when the linker finds a reference.
BASE_IMPORTS = {"_m_np": "numpy", "_m_runtime": "matlab_subset"}
LINKED_IMPORTS = {"_m_graph": "graph_runtime",
                  "_m_sparse": "sparse_runtime",
                  "_m_polygon": "polygon_runtime",
                  "_m_sdk": "sdk_links", "_m_streams": "file_stream_runtime",
                  "_m_video": "video_runtime", "_m_graphics": "graphics_export",
                  "_m_numeric": "matlab_numeric", "_m_reduce": "matlab_reductions", "_m_timer": "timer_runtime",
                  "_m_snapshot": "snapshot_contract", "_m_callback": "callback_runtime",
                  "_m_background": "background_runtime", "_m_serial": "serial_runtime",
                  "_m_nidmm": "nidmm_runtime", "_m_mat": "mat_archive",
                  "_m_image_files": "image_files", "_m_paths": "file_paths_runtime"}

# Target functions with explicit keyword contracts outside MATLAB arguments blocks.
TARGET_OPTIONS = {
    "_m_numeric.unique_tolerance": {"ByRows", "DataScale"},
    "_m_paths.write_lines": {"LineEnding"},
    "_m_polygon.polyshape": {"Simplify", "KeepCollinearPoints"},
    "_m_runtime.timetable": {"VariableNames"},
    "_m_serial.open_port": {"Timeout"},
    "_m_runtime.read_cells": {"FileType", "Delimiter", "Sheet"},
    "_m_runtime.staged_axes": {"Parent", "Units", "Position"},
    "_m_runtime.staged_figure": {"Visible", "Color", "Units", "MenuBar", "ToolBar", "HandleVisibility"},
    "_m_runtime.create_map": {"KeyType", "ValueType"},
    "_m_runtime.datetime_now": {"TimeZone", "Format"},
    "_m_runtime.not_a_time": {"TimeZone", "Format"},
    "_m_graphics.copy_figure_image": {"ContentType", "Resolution"},
    "_m_graphics.export_figure_graphics": {"Resolution", "ContentType", "BackgroundColor", "Padding"},
    "_m_runtime.contains_text": {"IgnoreCase"},
    "_m_runtime.make_valid_name": {"ReplacementStyle"},
}
OPEN_NAMED_CALLS = {"struct", "labkit.app.event.ListSelection", "jsonencode", "arrayfun", "cellfun", "table"}


AXES_INTERACTIONS = {"panInteraction": "pan", "zoomInteraction": "zoom",
                     "dataTipInteraction": "dataTip"}

# MATLAB name -> (target function, optional runtime module, dependency group).
OPTIONAL_BUILTINS = {
    **{name: ("_m_sparse." + name, None, "mat") for name in (
        "dmperm", "spfun", "sparse", "speye", "spdiags", "diag", "full", "kron", "ichol", "pcg", "bicgstab")},
    **{name: ("_m_polygon." + name, None, "geometry") for name in (
        "area", "polyshape", "centroid", "boundingbox", "boundary", "numboundaries", "holes",
        "triangulation", "incenter", "regions", "issimplified", "isinterior", "overlaps", "subtract", "union", "translate", "rotate", "scale")},
    "expm": ("_m_numeric.matrix_exponential", None, "mat"),
    "rcond": ("_m_numeric.reciprocal_condition", None, "mat"),
    "betainc": ("_m_numeric.incomplete_beta", None, "mat"),
    "betaincinv": ("_m_numeric.inverse_incomplete_beta", None, "mat"),
    "who": ("_m_mat.mat_inventory", None, "mat"),
    "whos": ("_m_mat.mat_details", None, "mat"),
    "load": ("_m_mat.load_mat", None, "mat"),
    "save": ("_m_mat.save_mat", None, "mat"),
    "scatteredInterpolant": ("_m_runtime.scattered_nearest", None, "mat"),
    "fminsearch": ("_m_numeric.minimize_simplex", None, "mat"),
    "fminbnd": ("_m_numeric.minimize_bounded", None, "mat"),
    "filter": ("_m_numeric.filter_values", None, "mat"),
    "parula": ("_m_runtime.parula", "parula_colors.py", None),
    "turbo": ("_m_runtime.turbo", "turbo_colors.py", None),
    "sheetnames": ("_m_runtime.workbook_sheet_names", "workbook_runtime.py", "workbooks"),
    "readcell": ("_m_runtime.read_cells", "workbook_runtime.py", "workbooks"),
    "openfig": ("_m_runtime.open_figure", "fig_runtime.py", "mat-objects"),
    "savefig": ("_m_runtime.save_figure", "fig_export.py", "mat"),
}

BUILTINS = {
    **{name: function for name, (function, _, _) in OPTIONAL_BUILTINS.items()},
    "validateattributes": "_m_runtime.validate_attributes",
    "inputParser": "_m_runtime.InputParser",
    "serialport": "_m_serial.open_port", "serialportlist": "_m_serial.list_ports",
    "write": "_m_serial.write_bytes", "flush": "_m_serial.flush",
    "log2": "_m_np.log2",
    "backgroundPool": "_m_background.background_pool",
    "parallel.pool.PollableDataQueue": "_m_background.PollableDataQueue",
    "parfeval": "_m_background.parfeval", "poll": "_m_background.poll",
    "send": "_m_background.send", "fetchOutputs": "_m_background.fetch_outputs",
    "cancel": "_m_background.cancel", "pause": "_m_background.pause",
    "warning": "_m_runtime.warning_state",
    "VideoReader": "_m_video.VideoReader", "VideoWriter": "_m_video.VideoWriter",
    "read": "_m_video.read_video", "readFrame": "_m_video.read_video",
    "hasFrame": "_m_video.has_video_frame", "open": "_m_video.open_video_writer",
    "writeVideo": "_m_video.write_video_frame", "movefile": "_m_paths.replace_file",
    "typecast": "_m_runtime.typecast", "swapbytes": "_m_runtime.swapbytes",
    "hot": "_m_runtime.hot",
    "bone": "_m_runtime.bone", "copper": "_m_runtime.copper",
    "gradient": "_m_numeric.gradient",
    "datetime": "_m_runtime.datetime_now",
    "eps": "_m_runtime.floating_spacing",
    "NaT": "_m_runtime.not_a_time",
    "isnat": "_m_runtime.is_not_a_time",
    "log1p": "_m_np.log1p",
    "writelines": "_m_paths.write_lines",
    "tempname": "_m_paths.tempname", "sign": "_m_np.sign", "setdiff": "_m_runtime.set_difference", "readlines": "_m_runtime.read_text_lines",
    "ismac": "_m_runtime.ismac", "ispc": "_m_runtime.ispc", "isunix": "_m_runtime.isunix",
    "inpolygon": "_m_numeric.in_polygon",
    "det": "_m_runtime.determinant", "norm": "_m_runtime.euclidean_norm",
    "optimset": "_m_numeric.optimization_options",
    "figure": "_m_runtime.staged_figure", "axes": "_m_runtime.staged_axes",
    "copyobj": "_m_runtime.copy_graphics_object",
    "close": "_m_runtime.close_figure", "exportgraphics": "_m_graphics.export_figure_graphics",
    "copygraphics": "_m_graphics.copy_figure_image", "print": "_m_graphics.print_staged_figure",
    "labkit.app.view.Snapshot": "_m_snapshot.Snapshot",
    "isequal": "_m_runtime.values_equal", "isequaln": "_m_runtime.values_equal",
    "drawnow": "_m_runtime.drawnow",
    "ancestor": "_m_runtime.graphics_ancestor", "getpixelposition": "_m_runtime.graphics_pixel_position",
    "log": "_m_np.log",
    "isappdata": "_m_runtime.has_graphics_appdata", "getappdata": "_m_runtime.get_graphics_appdata",
    "rmappdata": "_m_runtime.remove_graphics_appdata", "addlistener": "_m_runtime.add_graphics_listener",
    "setappdata": "_m_runtime.set_graphics_appdata",
    "gray": "_m_runtime.gray", "cool": "_m_runtime.cool",
    "jet": "_m_runtime.jet",
    "isprop": "_m_runtime.graphics_has_property",
    "gobjects": "_m_runtime.graphics_objects", "isgraphics": "_m_runtime.is_graphics", "isvalid": "_m_runtime.valid_handle",
    "allchild": "_m_runtime.graphics_children", "findobj": "_m_runtime.graphics_find", "findall": "_m_runtime.graphics_find_all",
    "linkaxes": "_m_runtime.graphics_link_axes", "dataTipTextRow": "_m_runtime.data_tip_row", "lines": "_m_runtime.graphics_lines",
    "arrayfun": "_m_runtime.array_fun", "cellfun": "_m_runtime.cell_fun",
    "tempdir": "_m_paths.tempdir", "height": "_m_runtime.table_height", "width": "_m_runtime.table_width", "pwd": "_m_paths.pwd", "getenv": "_m_paths.get_environment",
    "fileparts": "_m_paths.file_parts", "fopen": "_m_streams.open_file",
    "fclose": "_m_streams.close_file", "fread": "_m_streams.read_file", "strfind": "_m_runtime.strfind", "fwrite": "_m_streams.write_file", "fprintf": "_m_streams.write_formatted",
    "dir": "_m_paths.directory_entries", "isfile": "_m_paths.is_file", "isfolder": "_m_paths.is_folder",
    "imread": "_m_image_files.read_image", "imfinfo": "_m_image_files.image_dimensions",
    "isfloat": "_m_runtime.is_float", "imwrite": "_m_image_files.write_image",
    "strrep": "_m_runtime.replace_text", "replace": "_m_runtime.replace_string", "erase": "_m_runtime.erase_string",
    "fullfile": "_m_paths.fullfile", "exist": "_m_paths.exists",
    "table2array": "_m_runtime.table_to_array", "movevars": "_m_runtime.move_table_variables",
    "struct2cell": "_m_runtime.struct_to_cell",
    "struct": "_m_runtime.struct", "struct2table": "_m_runtime.struct_to_table", "median": "_m_reduce.median", "trapz": "_m_reduce.trapz",
    "eye": "_m_runtime.identity_matrix", "cov": "_m_runtime.sample_covariance",
    "complex": "_m_numeric.complex_values", "imag": "_m_np.imag", "angle": "_m_np.angle", "trace": "_m_np.trace",
    "sqrtm": "_m_runtime.symmetric_matrix_sqrt", "real": "_m_np.real",
    "timer": "_m_timer.fixed_spacing_timer", "start": "_m_timer.start_timer", "stop": "_m_timer.stop_timer",
    "polyfit": "_m_numeric.fit_polynomial", "polyval": "_m_numeric.evaluate_polynomial",
    "validatestring": "_m_runtime.validate_choice", "cummin": "_m_numeric.cumulative_min",
    "cummax": "_m_numeric.cumulative_max", "rank": "_m_numeric.matrix_rank",
    "asin": "_m_np.arcsin", "prod": "_m_reduce.product", "cumtrapz": "_m_reduce.cumulative_trapezoid",
    "griddedInterpolant": "_m_runtime.regular_interpolant", "inv": "_m_np.linalg.inv",
    "mode": "_m_numeric.vector_mode", "conncomp": "_m_graph.connected_components",
    "graph": "_m_graph.graph", "numedges": "_m_graph.numedges", "biconncomp": "_m_graph.biconncomp",
    "vecnorm": "_m_numeric.vector_norms", "uniquetol": "_m_numeric.unique_tolerance",
    "atan": "_m_np.arctan",
    "issorted": "_m_numeric.is_sorted",
    "perms": "_m_numeric.permutations", "atan2": "_m_np.arctan2",
    "cross": "_m_np.cross",
    "bitand": "_m_numeric.bit_and", "expm1": "_m_np.expm1",
    "dec2bin": "_m_numeric.binary_digits", "dec2hex": "_m_numeric.hex_digits",
    "bitxor": "_m_numeric.bit_xor",
    "abs": "_m_np.abs", "sum": "_m_reduce.sum_values",
    "cumsum": "_m_reduce.cumulative", "cumprod": "_m_reduce.cumulative",
    "isreal": "_m_np.isrealobj", "isfinite": "_m_np.isfinite", "isinf": "_m_np.isinf",
    "numel": "_m_runtime.numel", "any": "_m_runtime.logical_reduce", "all": "_m_runtime.logical_reduce", "min": "_m_reduce.minimum", "max": "_m_reduce.maximum",
    "sortrows": "_m_runtime.sort_rows",
    "interp1": "_m_runtime.interp1", "zeros": "_m_runtime.zeros", "sort": "_m_runtime.sort_vector", "unique": "_m_runtime.unique_values",
    "logical": "_m_runtime.logical_array", "islogical": "_m_runtime.is_logical", "strings": "_m_runtime.strings",
    "string.empty": "_m_runtime.empty_strings",
    "isvector": "_m_runtime.is_vector",
    "ischar": "_m_runtime.is_char", "isrow": "_m_runtime.is_row", "iscolumn": "_m_runtime.is_column",
    "isscalar": "_m_runtime.scalar", "isempty": "_m_runtime.empty",
    "string": "_m_runtime.string_array", "hex2dec": "_m_runtime.hex2dec", "char": "_m_runtime.char",
    "fieldnames": "_m_runtime.fieldnames", "rmfield": "_m_runtime.remove_fields", "isfield": "_m_runtime.isfield", "isnumeric": "_m_runtime.numeric",
    "orderfields": "_m_runtime.order_fields",
    "extractAfter": "_m_runtime.extract_after", "extractBefore": "_m_runtime.extract_before",
    "extractBetween": "_m_runtime.extract_between", "listfonts": "_m_runtime.listfonts",
    "str2double": "_m_runtime.str2double", "strtrim": "_m_runtime.strtrim", "strip": "_m_runtime.strip_text", "sprintf": "_m_runtime.sprintf",
    "tic": "_m_runtime.tic", "toc": "_m_runtime.toc",
    "compose": "_m_runtime.compose",
    "ismissing": "_m_runtime.is_missing",
    "split": "_m_runtime.split_text",
    "strjoin": "_m_runtime.join_text_vector",
    "native2unicode": "_m_runtime.decode_native_text",
    "join": "_m_runtime.join_strings", "newline": "_m_runtime.newline",
    "jsonencode": "_m_runtime.json_encode", "jsondecode": "_m_runtime.json_decode",
    "fileread": "_m_runtime.read_text_file",
    "ismatrix": "_m_runtime.is_matrix", "intmin": "_m_runtime.integer_min",
    "isa": "_m_runtime.isa_value", "rgb2hsv": "_m_numeric.rgb_to_hsv", "hsv2rgb": "_m_numeric.hsv_to_rgb",
    "ndims": "_m_runtime.num_dimensions", "intmax": "_m_runtime.integer_max",
    "ones": "_m_runtime.ones", "conv2": "_m_numeric.convolve_same",
    "fillmissing": "_m_numeric.fill_missing", "interp2": "_m_numeric.interpolate_grid", "ind2rgb": "_m_numeric.indexed_rgb",
    "repelem": "_m_runtime.repeat_elements",
    "meshgrid": "_m_numeric.mesh_grid", "exp": "_m_np.exp", "ceil": "_m_np.ceil",
    "linspace": "_m_runtime.linear_space",
    "size": "_m_runtime.size", "squeeze": "_m_runtime.squeeze_array", "reshape": "_m_runtime.reshape", "diff": "_m_runtime.diff_values",
    "startsWith": "_m_runtime.starts_with", "endsWith": "_m_runtime.ends_with", "strcmp": "_m_runtime.text_equal",
    "strcmpi": "_m_runtime.text_equal_ignore_case",
    "cast": "_m_runtime.cast_numeric", "class": "_m_runtime.class_of_value",
    "isinteger": "_m_runtime.is_integer", "gcd": "_m_runtime.integer_gcd",
    "double": "_m_runtime.double", "isstruct": "_m_runtime.isstruct", "istable": "_m_runtime.is_table", "isstring": "_m_runtime.is_string", "iscell": "_m_runtime.is_cell",
    "strlength": "_m_runtime.strlength", "round": "_m_runtime.round_scalar",
    "dot": "_m_runtime.vector_dot", "sqrt": "_m_np.sqrt", "hypot": "_m_np.hypot", "mod": "_m_np.mod",
    "RandStream": "_m_numeric.random_stream", "rand": "_m_numeric.uniform_samples",
    "randi": "_m_numeric.integer_samples", "randperm": "_m_numeric.random_permutation",
    **{name: "_m_numeric.moving_window" for name in ("movmean", "movmedian", "movsum", "movmin", "movmax")},
    "ndgrid": "_m_numeric.dimension_grid", "deal": "_m_numeric.deal_values",
    "nchoosek": "_m_numeric.combinations", "triu": "_m_numeric.upper_triangle",
    "pagemtimes": "_m_numeric.page_product", "pageinv": "_m_numeric.page_inverse",
    "xor": "_m_np.logical_xor", "tanh": "_m_np.tanh", "atanh": "_m_np.arctanh",
    "contourc": "_m_numeric.binary_contours",
    "chol": "_m_numeric.cholesky_upper", "eig": "_m_numeric.eigenpairs",
    "mink": "_m_numeric.smallest", "maxk": "_m_numeric.largest",
    "mat2cell": "_m_numeric.partition_matrix",
    "permute": "_m_numeric.permute_dimensions", "circshift": "_m_numeric.circular_shift",
    "rot90": "_m_numeric.quarter_turns", "sub2ind": "_m_numeric.linear_indices",
    "flip": "_m_runtime.flip_values", "flipud": "_m_runtime.flip_rows", "fliplr": "_m_runtime.flip_columns",
    "deg2rad": "_m_np.deg2rad", "sin": "_m_np.sin", "cos": "_m_np.cos", "tan": "_m_numeric.tangent", "conv": "_m_numeric.convolve_vector",
    "fft": "_m_numeric.fft_values", "ifft": "_m_numeric.ifft_values", "nextpow2": "_m_numeric.next_power_exponent", "conj": "_m_np.conjugate",
    "acosd": "_m_runtime.acosd",
    "sind": "_m_runtime.sind", "cosd": "_m_runtime.cosd", "atan2d": "_m_runtime.atan2d",
    "ismember": "_m_runtime.is_member",
    "intersect": "_m_runtime.set_intersection",
    "find": "_m_runtime.find", "log10": "_m_np.log10", "floor": "_m_np.floor", "fix": "_m_np.trunc",
    "count": "_m_runtime.count_text", "contains": "_m_runtime.contains_text", "regexp": "_m_runtime.regex_match",
    "lower": "_m_runtime.lower_text", "upper": "_m_runtime.upper_text", "regexprep": "_m_runtime.regex_replace",
    "nnz": "_m_np.count_nonzero", "isnan": "_m_np.isnan", "mean": "_m_reduce.mean",
    "Inf": "_m_runtime.inf_array", "inf": "_m_runtime.inf_array",
    "NaN": "_m_runtime.nan_array", "nan": "_m_runtime.nan_array",
    "isdatetime": "_m_runtime.is_datetime",
    "readtable": "_m_runtime.read_csv_table",
    "var": "_m_reduce.sample_variance",
    "length": "_m_runtime.array_length", "xcorr": "_m_runtime.cross_correlation", "discretize": "_m_runtime.discretize_values", "accumarray": "_m_runtime.accumulate_values",
    "std": "_m_reduce.sample_std", "cell": "_m_runtime.make_cell", "table": "_m_runtime.table", "timetable": "_m_runtime.timetable", "seconds": "_m_runtime.seconds",
    "cellstr": "_m_runtime.cellstr", "num2cell": "_m_runtime.num_to_cell", "cell2struct": "_m_runtime.cell2struct",
    "cell2mat": "_m_runtime.cell_to_matrix",
    "repmat": "_m_runtime.repeat_cell", "cat": "_m_runtime.concatenate_dimension", "vertcat": "_m_runtime.vertcat",
    "error": "_m_runtime.raise_error", "assert": "_m_runtime.assert_condition", "rethrow": "_m_runtime.rethrow",
    "MException": "_m_runtime.make_exception", "addCause": "_m_runtime.add_exception_cause",
    "throwAsCaller": "_m_runtime.rethrow",

    "matlab.lang.makeValidName": "_m_runtime.make_valid_name",
    "isvarname": "_m_runtime.is_variable_name",
    "containers.Map": "_m_runtime.create_map",
    "isKey": "_m_runtime.map_has_key", "keys": "_m_runtime.map_keys", "remove": "_m_runtime.map_remove",
    "nargin": "_m_runtime.function_input_count",
    "matlab.lang.makeUniqueStrings": "_m_runtime.make_unique_strings",
}
ONE_INPUT = {"mode", "trace", "angle", "imag", "isnat", "isdatetime", "isvector", "sheetnames", "ismissing", "hot", "cool", "turbo", "log1p", "sign", "det", "isvalid", "close", "dir", "getenv", "class", "isinteger", "isreal", "acosd", "fix", "ischar", "isrow", "iscolumn", "flipud", "fliplr", "deg2rad", "sin", "cos", "tan", "table2array", "strtrim", "struct2cell", "ismatrix", "intmin", "rgb2hsv", "hsv2rgb", "ndims", "intmax", "jet", "gray", "imread", "imfinfo", "isfile", "isfolder", "double", "isstruct", "istable", "squeeze", "isstring", "iscell", "strlength", "jsondecode", "fileread"}
MATRIX_OPERATORS = {"*": "times", "/": "right_divide", "\\": "left_divide"}
OPS = {
    "+": "add", "-": "subtract", ".*": "multiply", "./": "divide",
    ">=": "greater_equal", "<=": "less_equal", "<": "less", ">": "greater",
    "==": "equal", "~=": "not_equal", "&": "logical_and", "|": "logical_or",
}


def ident(node):
    name = str(node)
    if not name.isidentifier() or name.startswith("_m_"):
        fail(node, "semantic", f"unsupported identifier {name}")
    return f"_m_kw_{name}" if keyword.iskeyword(name) or name in ("len", "locals", "slice") else name


def snapshot_expression(node, locals_with_snapshot):
    if isinstance(node, a.Identifier):
        return ident(node) in locals_with_snapshot
    if isinstance(node, a.Reference):
        if str(node.n_ident) == "labkit.app.view.Snapshot":
            return True
        if isinstance(node.n_ident, a.Selection):
            return snapshot_expression(node.n_ident.n_prefix, locals_with_snapshot)
    return False


class Variables(a.AST_Visitor):
    def __init__(self):
        self.names = set()
        self.mentions = Counter()
        self.assigned_expressions = []

    def visit(self, node, parent, relation):
        if isinstance(node, a.Identifier) and str(node) != "~":
            self.mentions[ident(node)] += 1
        if (isinstance(parent, a.Simple_Assignment_Statement) and relation == "LHS"
                and isinstance(node, (a.Selection, a.Dynamic_Selection))
                and isinstance(node.n_prefix, a.Identifier)):
            self.names.add(ident(node.n_prefix))
        if isinstance(parent, (a.General_For_Statement, a.Try_Statement)) and isinstance(node, a.Identifier):
            if node is parent.n_ident:
                self.names.add(ident(node))
        if isinstance(parent, (a.Simple_Assignment_Statement, a.Compound_Assignment_Statement)):
            if relation == "LHS" and isinstance(node, (a.Reference, a.Cell_Reference)) and isinstance(node.n_ident, a.Identifier):
                self.names.add(ident(node.n_ident))
            if relation == "LHS" and isinstance(node, a.Identifier):
                if str(node) != "~":
                    self.names.add(ident(node))
                    if isinstance(parent, a.Simple_Assignment_Statement):
                        self.assigned_expressions.append((ident(node), parent.n_rhs))


def named_constraints(node):
    if len(node.l_validation) != 1:
        return ()
    return tuple(item for item in node.l_validation[0].l_items
                 if isinstance(item, a.Entity_Constraints) and isinstance(item.n_name, a.Selection))


class Emitter:
    def __init__(self, targets, links=None, resolve=None, *, named_targets=None,
                 variadic_targets=None, asset_path=None):
        self.targets = targets
        self.links = links or {}
        self.resolve = resolve
        self.features = set()
        self.named_targets = named_targets if named_targets is not None else {}
        self.variadic_targets = variadic_targets if variadic_targets is not None else set()
        self.asset_path = asset_path
        self.event_callback = False
        self.index_target = None
        self.lambda_captures = None

    def function(self, node, generated_name=None, context_slot=None, *, enclosing=None):
        signature = node.n_sig
        if enclosing is not None and node.l_nested:
            fail(node, "semantic", "only one lexical level of nested functions is linked")
        name = ident(signature.n_name)
        inputs = [None if str(var) == "~" else ident(var)
                  for var in signature.l_inputs]
        self.context = inputs[context_slot] if context_slot is not None and inputs else None
        outputs = [ident(var) for var in signature.l_outputs]
        found = Variables()
        node.n_body.visit(node, found, "body")
        declared = {name for name in inputs if name is not None} | set(outputs)
        self.persistent_declarations = set()
        persistent_names = set()
        for statement in node.n_body.l_statements:
            if not isinstance(statement, a.Persistent_Statement):
                break
            if enclosing is not None:
                fail(statement, "semantic", "persistent declarations in nested functions are not linked")
            names = {ident(item) for item in statement.l_names}
            if names & declared:
                fail(statement, "semantic", "persistent names cannot be function inputs or outputs")
            persistent_names.update(names)
            self.persistent_declarations.add(statement)
        shared = set() if enclosing is None else enclosing.locals - declared
        if enclosing is not None and self.context is None and enclosing.context in shared:
            self.context = enclosing.context
        self.locals = declared | found.names | shared | persistent_names
        self.nested = {} if enclosing is None else enclosing.nested
        if enclosing is None:
            self.nested = {
                str(child.n_sig.n_name): (f"_m_nested_{ident(child.n_sig.n_name)}", len(child.n_sig.l_outputs))
                for child in node.l_nested
            }
        self.cleanup_slots = {name for name, count in found.mentions.items()
                              if count == 1 and name not in inputs and name not in outputs}
        self.snapshots = set()
        for _ in found.assigned_expressions:
            self.snapshots.update(name for name, value in found.assigned_expressions
                                  if snapshot_expression(value, self.snapshots))
        self.output = ", ".join(outputs) or "None"
        if len(outputs) > 1:
            # Callers select the requested prefix. MATLAB allows later
            # outputs to remain unassigned when nargout excludes them.
            self.output = ", ".join(f"({name} if _m_nargout >= {i} else None)"
                                    for i, name in enumerate(outputs, 1))
        self.switch_count = 0
        self.catch_count = 0
        self.multi_count = 0
        self.scoped_cleanup = set()
        variadic = bool(inputs and inputs[-1] == "varargin")
        fixed = inputs[:-1] if variadic else inputs
        constraints = node.l_validation[0].l_items if len(node.l_validation) == 1 else ()
        named = list(named_constraints(node))
        options_var = None
        if named:
            options_var = fixed[-1] if fixed else None
            fixed = fixed[:-1]
            positional = list(constraints[:len(fixed)])
            if (variadic or not options_var or list(constraints) != positional + named
                    or any(not isinstance(item.n_name.n_prefix, a.Identifier)
                           or ident(item.n_name.n_prefix) != options_var or item.n_default_value is None
                           for item in named)):
                fail(node, "semantic", "Named arguments require a trailing options structure and defaults")
        function_name = generated_name or name
        keyword_args = ", **_m_options" if options_var else ""
        body = [f"def {function_name}(*_m_args, _m_nargout={len(outputs)}{keyword_args}):"]
        mutated = sorted((shared & found.names) | persistent_names)
        if mutated:
            body.append(f"    nonlocal {', '.join(mutated)}")
        body.append("    _m_nargin = len(_m_args)")
        if variadic:
            body.append(f"    varargin = _m_runtime.Cell(_m_runtime.argument(v) for v in _m_args[{len(fixed)}:])")
        elif not options_var:
            body.extend([f"    if _m_nargin > {len(fixed)}:",
                         "        raise _m_runtime.NumericalError('Too many input arguments.', identifier='MATLAB:TooManyInputs')"])
        for k, var in enumerate(fixed):
            if var is None:
                continue
            body.append(f"    {var} = _m_runtime.argument(_m_args[{k}]) if _m_nargin > {k} else _m_runtime.MISSING")
        if node.l_validation:
            if variadic or len(node.l_validation) != 1 or node.l_validation[0].l_attr:
                fail(node, "semantic", "only one positional input arguments block is linked")
            block = node.l_validation[0]
            if len(block.l_items) != len(fixed) + len(named):
                fail(block, "semantic", "arguments block must enumerate the positional inputs")
            validations = list(zip(fixed, block.l_items[:len(fixed)], strict=True))
            if options_var:
                keys = tuple(str(item.n_name.n_field) for item in named)
                body.append(f"    {options_var} = _m_runtime.named_arguments(_m_args[{len(fixed)}:], _m_options, {keys!r})")
                validations.extend((f"{options_var}[{key!r}]", constraint)
                                   for key, constraint in zip(keys, named, strict=True))
            for index, (var, constraint) in enumerate(validations):
                if not isinstance(constraint, a.Entity_Constraints):
                    fail(constraint, "semantic", "unlinked argument constraint declaration")
                if var is None and str(constraint.n_name) == "~":
                    body.extend((f"    if _m_nargin <= {index}:",
                                 "        _m_runtime.missing_argument()"))
                    continue
                if index < len(fixed) and (not isinstance(constraint.n_name, a.Identifier)
                                           or str(constraint.n_name) == "~" or ident(constraint.n_name) != var):
                    fail(constraint, "semantic", "Arguments block must match the function signature")
                cls = str(constraint.n_class_name) if constraint.n_class_name else ""
                validators = tuple(str(item) for item in constraint.l_fun_constraint)
                if cls not in ("", "double", "logical", "string", "struct", "table", "function_handle", "labkit.app.CallbackContext", "labkit.app.event.ListSelection", "labkit.app.event.TableCellSelection", "labkit.app.event.TableCellEdit", "labkit.app.event.IntervalScroll"):
                    fail(constraint, "semantic", f"unlinked arguments class {cls}")
                if any(item not in ("mustBeFinite", "mustBePositive", "mustBeNonnegative", "mustBeInteger", "mustBeReal", "mustBeNonempty")
                       for item in validators):
                    fail(constraint, "semantic", f"unlinked argument validator {validators}")
                dims = constraint.l_dim_constraint
                if dims and (len(dims) != 2 or any(token.kind == "NUMBER" and not str(token.value).isdecimal() for token in dims)):
                    fail(constraint, "semantic", "only two-dimensional integer or colon constraints are linked")
                shape = tuple(int(token.value) if token.kind == "NUMBER" else None for token in dims)
                if constraint.n_default_value is not None:
                    body.extend((f"    if {var} is _m_runtime.MISSING:",
                                 f"        {var} = {self.expression(constraint.n_default_value)}"))
                body.append(f"    {var} = _m_runtime.validate_argument({var}, {cls!r}, {shape!r}, {validators!r})")
        for child in node.l_nested:
            name, _ = self.nested[str(child.n_sig.n_name)]
            emitter = Emitter(self.targets, links=self.links, resolve=self.resolve,
                              named_targets=self.named_targets, variadic_targets=self.variadic_targets,
                              asset_path=self.asset_path)
            code = emitter.function(child, generated_name=name, enclosing=self)
            body.extend("    " + line for line in code.splitlines())
        statements = self.statements(node.n_body, 1) + [f"    return {self.output}"]
        if self.scoped_cleanup:
            statements = ["    with _m_runtime.CleanupScope() as _m_cleanup:",
                          *("    " + line for line in statements)]
        code = body + statements
        if persistent_names:
            factory = f"_m_bind_{function_name}"
            code = [f"def {factory}():",
                    *(f"    {name} = _m_np.empty((0, 0))" for name in sorted(persistent_names)),
                    *("    " + line for line in code),
                    f"    return {function_name}",
                    f"{function_name} = {factory}()"]
        code.append(f"{function_name}._m_inputs = {-len(inputs) if variadic else len(inputs)}")
        return "\n".join(code)

    def statements(self, body, depth):
        lines = []
        pad = "    " * depth
        for node in body.l_statements:
            self.features.add(type(node).__name__)
            if isinstance(node, a.Persistent_Statement):
                if node not in self.persistent_declarations:
                    fail(node, "semantic", "persistent declarations must precede executable statements")
                continue
            if isinstance(node, a.Simple_Assignment_Statement):
                target = node.n_lhs
                if (isinstance(node.n_rhs, a.Reference) and str(node.n_rhs.n_ident) == "onCleanup"
                        and "onCleanup" not in self.locals and "onCleanup" not in self.targets
                        and "onCleanup" not in self.links
                        and (self.resolve is None or self.resolve("onCleanup", None) is None)):
                    args = node.n_rhs.l_args
                    if (not isinstance(target, a.Identifier)
                            or ident(target) not in self.cleanup_slots or len(args) != 1
                            or not isinstance(args[0], a.Lambda_Function) or args[0].l_parameters):
                        fail(node, "semantic", "onCleanup requires an unused function-local cleanup variable")
                    slot = str(target)
                    self.scoped_cleanup.add(slot)
                    action = self.expression(args[0], lambda_outputs=0)
                    lines.append(f"{pad}_m_cleanup.register({slot!r}, {action})")
                    continue
                right = self.expression(node.n_rhs)
                lines.append(pad + self.assignment(target, right))
            elif isinstance(node, a.Compound_Assignment_Statement):
                ref = node.n_rhs
                targets = node.l_lhs
                if isinstance(ref, a.Reference):
                    right = self.call(ref, len(targets))
                elif (isinstance(ref, a.Identifier) and str(ref) == "computer" and len(targets) == 2
                      and str(targets[0]) == "~" and "computer" not in self.locals):
                    right = "(None, 2**48 - 1)"
                else:
                    fail(node, "semantic", "multi-output assignment requires a linked call")
                if all(isinstance(target, a.Identifier) for target in targets):
                    names = ["_m_discard" if str(target) == "~" else ident(target) for target in targets]
                    lines.append(f"{pad}{', '.join(names)} = {right}")
                else:
                    self.multi_count += 1
                    names = [f"_m_multi_{self.multi_count}_{index}" for index in range(len(targets))]
                    lines.append(f"{pad}{', '.join(names)} = {right}")
                    for target, name in zip(targets, names, strict=True):
                        if str(target) != "~":
                            lines.append(pad + self.assignment(target, name))
            elif isinstance(node, a.If_Statement):
                for action in node.l_actions:
                    kind = action.kind()
                    if kind == "else":
                        lines.append(f"{pad}else:")
                    else:
                        keyword = "elif" if kind == "elseif" else "if"
                        lines.append(f"{pad}{keyword} {self.condition(action.n_expr)}:")
                    lines.extend(self.statements(action.n_body, depth + 1))
            elif isinstance(node, a.Switch_Statement):
                self.switch_count += 1
                local = f"_m_switch_{self.switch_count}"
                lines.append(f"{pad}{local} = {self.expression(node.n_expr)}")
                for index, action in enumerate(node.l_actions):
                    if action.kind() == "otherwise":
                        lines.append(pad + "else:")
                    else:
                        branch = "if" if index == 0 else "elif"
                        case = self.expression(action.n_expr)
                        lines.append(f"{pad}{branch} _m_runtime.switch_matches({local}, {case}):")
                    lines.extend(self.statements(action.n_body, depth + 1))
            elif isinstance(node, a.General_For_Statement):
                var = ident(node.n_ident)
                values = self.expression(node.n_expr)
                lines.append(f"{pad}for {var} in _m_runtime.for_columns({values}):")
                lines.extend(self.statements(node.n_body, depth + 1))
            elif isinstance(node, a.While_Statement):
                lines.append(f"{pad}while {self.condition(node.n_guard)}:")
                lines.extend(self.statements(node.n_body, depth + 1))
            elif isinstance(node, a.Break_Statement):
                lines.append(pad + "break")
            elif isinstance(node, a.Continue_Statement):
                lines.append(pad + "continue")
            elif isinstance(node, a.Try_Statement):
                lines.append(pad + "try:")
                lines.extend(self.statements(node.n_body, depth + 1))
                if node.n_ident:
                    self.catch_count += 1
                    alias = f"_m_caught_{self.catch_count}"
                    lines.append(f"{pad}except _m_runtime.NumericalError as {alias}:")
                    lines.append(f"{pad}    {ident(node.n_ident)} = {alias}")
                else:
                    lines.append(pad + "except _m_runtime.NumericalError:")
                lines.extend(self.statements(node.n_handler, depth + 1) if node.n_handler else [pad + "    pass"])
            elif (isinstance(node, a.Naked_Expression_Statement)
                  and (isinstance(node.n_expr, a.Reference)
                       or isinstance(node.n_expr, a.Function_Call) and node.n_expr.variant == "command")):
                lines.append(pad + self.call(node.n_expr, outputs=0))

            elif isinstance(node, a.Return_Statement):
                lines.append(f"{pad}return {self.output}")
            else:
                fail(node, "code generation", type(node).__name__)
        return lines or [pad + "pass"]

    def assignment(self, target, right):
        if isinstance(target, a.Reference) and target.l_args:
            left = self.expression(target.n_ident)
            keys = self.subscripts(left, target.l_args)
            count = len(target.l_args)
            if count >= 3:
                updated = f"_m_runtime.assign_tensor({left}, {right}, {keys})"
            else:
                operation = "assign_index" if count == 1 else "assign_index2"
                value = (f"locals().get({left!r}, _m_runtime.MISSING)"
                         if count == 1 and isinstance(target.n_ident, a.Identifier) else left)
                if count == 1 and isinstance(target.n_ident, a.Selection):
                    parent = self.expression(target.n_ident.n_prefix)
                    value = f"_m_runtime.indexed_field({parent}, {str(target.n_ident.n_field)!r})"
                updated = f"_m_runtime.{operation}({value}, {keys}, {right})"
            if isinstance(target.n_ident, a.Cell_Reference):
                return self.assignment(target.n_ident, updated)
            return f"{left} = {updated}"
        if isinstance(target, a.Cell_Reference) and len(target.l_args) in (1, 2):
            left = self.expression(target.n_ident)
            keys = self.subscripts(left, target.l_args)
            return f"{left} = _m_runtime.assign_cell({left}, {right}, {keys})"
        if isinstance(target, (a.Selection, a.Dynamic_Selection)) and isinstance(target.n_prefix, a.Identifier):
            root = ident(target.n_prefix)
            field = (repr(str(target.n_field)) if isinstance(target, a.Selection)
                     else f"_m_runtime.field({self.expression(target.n_field)})")
            return (f"{root} = _m_runtime.assign_scalar_field("
                    f"locals().get({root!r}, _m_runtime.MISSING), {field}, {right})")
        if isinstance(target, (a.Identifier, a.Selection, a.Dynamic_Selection)):
            left = self.expression(target)
            return f"{left} = _m_runtime.clone({right})"
        fail(target, "semantic", "unlinked assignment target")

    @staticmethod
    def is_cell_spread(node):
        return (isinstance(node, a.Cell_Reference) and len(node.l_args) == 1
                and isinstance(node.l_args[0], (a.Reshape, a.Range_Expression, a.Matrix_Expression)))

    def spread(self, node):
        self.features.add("CellSpread")
        target = self.expression(node.n_ident)
        if not isinstance(node.l_args[0], a.Reshape):
            key = self.subscripts(target, node.l_args)
            target = f"_m_runtime.index_cell({target}, {key})"
        return f"*_m_runtime.cell_spread({target})"

    def concatenation_item(self, item):
        if isinstance(item, a.Selection):
            return self.qualified_value(item) or f"*_m_runtime.field_values({self.expression(item.n_prefix)}, {str(item.n_field)!r})"
        if isinstance(item, a.Dynamic_Selection):
            key = self.expression(item.n_field)
            return f"*_m_runtime.field_values({self.expression(item.n_prefix)}, _m_runtime.field({key}))"
        if self.is_cell_spread(item):
            return self.spread(item)
        return self.expression(item)

    def bare_call(self, node):
        name = str(node)
        target = self.nested.get(name) or self.links.get(name)
        if target is None and self.resolve is not None:
            target = self.resolve(name, None, node)
        if target is None and name in ("backgroundPool", "parallel.pool.PollableDataQueue"):
            return f"{BUILTINS[name]}()"
        if target is None:
            return None
        function, arity = target
        if arity < 1:
            fail(node, "semantic", f"{name} requires an output in a value expression")
        arguments = "_m_nargout=1" if function.startswith(("_linked_", "_m_nested_")) else ""
        return f"{function}({arguments})"

    def qualified_value(self, node):
        head = node.n_prefix
        while isinstance(head, a.Selection):
            head = head.n_prefix
        if isinstance(head, a.Identifier) and ident(head) not in self.locals:
            return self.bare_call(node)
        return None

    def condition(self, node):
        if isinstance(node, a.Binary_Operation) and node.t_op.value in ("&", "|"):
            join = "and" if node.t_op.value == "&" else "or"
            return f"({self.condition(node.n_lhs)} {join} {self.condition(node.n_rhs)})"
        return f"_m_runtime.condition_truth({self.expression(node)})"

    def expression(self, node, *, lambda_outputs=1):
        self.features.add(type(node).__name__)
        if isinstance(node, a.Identifier):
            name = ident(node)
            constants = {"flintmax": "2**53", "realmax": "_m_np.finfo(float).max", "true": "True", "false": "False", "NaN": "_m_runtime.nan", "Inf": "_m_np.inf", "inf": "_m_np.inf", "nargin": "_m_nargin", "nargout": "_m_nargout", "eps": "_m_runtime.eps", "realmin": "_m_runtime.realmin", "pi": "_m_np.pi", "namelengthmax": "_m_runtime.name_length_max"}
            if name == "end" and self.index_target is not None:
                target, axis, rank = self.index_target
                return f"_m_runtime.end_index({target}, {axis}, {rank})"
            if name in self.locals:
                if self.lambda_captures is not None:
                    self.lambda_captures.add(name)
                return name
            if name == "mfilename" and name not in self.nested and (
                    self.resolve is None or self.resolve(name, None) is None):
                return repr(Path(node.loc().filename).stem)
            if name in ("ismac", "ispc", "isunix"):
                return f"_m_runtime.{name}()"
            if name == "inputParser" and name not in self.nested and (
                    self.resolve is None or self.resolve(name, None) is None):
                return "_m_runtime.InputParser()"
            if name == "listfonts":
                target = self.nested.get(name)
                if target is None and self.resolve is not None:
                    target = self.resolve(name, None)
                if target is not None:
                    if target[1] < 1:
                        fail(node, "semantic", "listfonts shadow must provide an output")
                    return f"{target[0]}(_m_nargout=1)"
                return "_m_runtime.listfonts()"
            if name in ("newline", "pwd", "tic", "tempdir", "tempname"):
                return f"{BUILTINS[name]}()"
            if name in constants:
                return constants[name]
            target = self.bare_call(node)
            if target is not None:
                return target
            if name in AXES_INTERACTIONS:
                return f"_m_runtime.AxisInteraction({AXES_INTERACTIONS[name]!r})"
            fail(node, "semantic", f"unresolved variable {name}")
        if isinstance(node, a.Function_Pointer):
            name = str(node.n_name)
            target = self.nested.get(name)
            if target is None and name not in self.locals and self.resolve is not None:
                target = self.resolve(name, None, node)
            if target is not None:
                return f"_m_runtime.NestedFunction({target[0]}, {target[1]})"
            if name == "centroid" and name not in self.locals:
                if lambda_outputs > 2:
                    fail(node, "semantic", "centroid returns at most two coordinates")
                if lambda_outputs == 1:
                    return "_m_runtime.AnonymousFunction(lambda p: _m_polygon.centroid(p)[0], 1)"
                return "_m_runtime.AnonymousFunction(_m_polygon.centroid, 1)"
            if name in ("isempty", "isfile", "area", "numel", "nnz", "min", "max") and name not in self.locals:
                return f"_m_runtime.AnonymousFunction({BUILTINS[name]}, 1)"
            fail(node, "semantic", f"unlinked function handle {name}")
        if isinstance(node, a.Lambda_Function):
            if self.lambda_captures is not None:
                fail(node, "semantic", "nested anonymous functions are not linked")
            parameters = [f"_m_ignored_{index}" if str(parameter) == "~" else ident(parameter)
                          for index, parameter in enumerate(node.l_parameters)]
            enclosing = self.locals
            self.locals = enclosing | set(parameters)
            self.lambda_captures = set()
            try:
                call_body = isinstance(node.n_body, (a.Reference, a.Function_Call))
                if lambda_outputs > 1 and not call_body:
                    fail(node, "semantic", "Multiple anonymous outputs require a function call body")
                if lambda_outputs != 1 and call_body:
                    body = self.call(node.n_body, outputs=lambda_outputs)
                else:
                    body = self.expression(node.n_body)
                # A stored callback can be invoked as a statement or as an
                # expression. Preserve the caller's output request when an
                # anonymous function forwards to a captured handle.
                discard = None
                if (lambda_outputs == 1 and isinstance(node.n_body, a.Reference)
                        and isinstance(node.n_body.n_ident, a.Identifier)
                        and ident(node.n_body.n_ident) in self.locals
                        and len(node.n_body.l_args) == 1
                        and not isinstance(node.n_body.l_args[0], (a.Reshape, a.Range_Expression))):
                    target = self.expression(node.n_body.n_ident)
                    discard = (f"_m_runtime.index({target}, "
                               f"{self.subscripts(target, node.n_body.l_args)}, outputs=0)")
                captures = sorted(self.lambda_captures - set(parameters))
            finally:
                self.locals, self.lambda_captures = enclosing, None
            bindings = [*parameters, *(f"{name}=_m_runtime.clone({name})" for name in captures)]
            signature = ", ".join(bindings)
            action = f", discard=lambda {signature}: {discard}" if discard else ""
            return f"_m_runtime.AnonymousFunction(lambda {signature}: {body}, {len(parameters)}{action})"
        if isinstance(node, a.Selection):
            return self.qualified_value(node) or f"{self.expression(node.n_prefix)}[{str(node.n_field)!r}]"
        if isinstance(node, a.Dynamic_Selection):
            return f"{self.expression(node.n_prefix)}[_m_runtime.field({self.expression(node.n_field)})]"
        if isinstance(node, a.Cell_Reference):
            if not 1 <= len(node.l_args) <= 2 or isinstance(node.l_args[-1], a.Reshape):
                fail(node, "semantic", "brace reads require an explicit element or table column")
            target = self.expression(node.n_ident)
            return f"_m_runtime.cell_index({target}, {self.subscripts(target, node.l_args)})"
        if isinstance(node, a.Number_Literal):
            return repr(literal_number(node, "code generation", allow_complex=True))
        if isinstance(node, a.String_Literal):
            return f"_m_runtime.text({literal_text(node)!r})"
        if isinstance(node, a.Char_Array_Literal):
            return repr(literal_text(node))
        if isinstance(node, a.Range_Expression):
            first = self.expression(node.n_first)
            last = self.expression(node.n_last)
            stride = self.expression(node.n_stride) if node.n_stride else "1"
            return f"_m_runtime.colon({first}, {last}, {stride})"
        if isinstance(node, a.Cell_Expression):
            rows = [row for row in node.n_content.l_items if row.l_items]
            if len(rows) > 1:
                rendered = [", ".join(self.concatenation_item(item) for item in row.l_items) for row in rows]
                return "_m_runtime.cell_literal_rows([" + ", ".join(f"[{row}]" for row in rendered) + "])"
            args = [self.concatenation_item(item) for item in rows[0].l_items] if rows else []
            return f"_m_runtime.Cell([{', '.join(args)}])"
        if isinstance(node, a.Matrix_Expression):
            rows = [row for row in node.n_content.l_items if row.l_items]
            if not rows:
                return "_m_np.empty((0, 0), dtype=float)"
            if len(rows) == 1:
                values = ", ".join(self.concatenation_item(item) for item in rows[0].l_items)
                return f"_m_runtime.row([{values}])"
            if all(len(row.l_items) == 1 for row in rows):
                values = []
                for row in rows:
                    item = row.l_items[0]
                    value = self.expression(item)
                    if (isinstance(item, a.Reference) and len(item.l_args) == 1
                            and isinstance(item.l_args[0], a.Reshape)):
                        value = f"_m_runtime.concatenate_column_operand({value})"
                    values.append(value)
                return f"_m_runtime.column([{', '.join(values)}])"
            values = [", ".join(self.expression(item) for item in row.l_items) for row in rows]
            rendered = ", ".join(f"_m_runtime.row([{value}])" for value in values)
            return f"_m_runtime.matrix([{rendered}])"
        if isinstance(node, a.Reference):
            return self.call(node)
        if isinstance(node, a.Unary_Operation):
            op = node.t_op.value
            expr = self.expression(node.n_expr)
            if op == "~":
                return f"_m_np.logical_not({expr})"
            if op in (".'", "'"):
                conjugate = op == "'"
                return f"_m_runtime.transpose_vector({expr}, conjugate={conjugate!r})"
            if op in ("-", "+"):
                return f"({op}{expr})"
            fail(node, "code generation", f"unary operator {op}")
        if isinstance(node, a.Binary_Operation):
            op = node.t_op.value
            left = self.expression(node.n_lhs)
            right = self.expression(node.n_rhs)
            if op in ("&&", "||"):
                join = "and" if op == "&&" else "or"
                return f"(_m_runtime.short_circuit_truth({left}) {join} _m_runtime.short_circuit_truth({right}))"
            if op == ".^":
                return f"_m_runtime.pairwise('float_power', {left}, {right})"
            if op == "^":
                return f"_m_runtime.power({left}, {right})"
            if op in MATRIX_OPERATORS:
                name = MATRIX_OPERATORS[op]
                return f"_m_runtime.{name}({left}, {right})"
            if op in OPS:
                return f"_m_runtime.pairwise({OPS[op]!r}, {left}, {right})"
            fail(node, "code generation", f"binary operator {op}")
        fail(node, "code generation", type(node).__name__)


    def subscripts(self, target, arguments):
        previous = self.index_target
        try:
            keys = []
            for axis, arg in enumerate(arguments, 1):
                self.index_target = (target, axis if len(arguments) > 1 else None, len(arguments))
                keys.append("slice(None)" if isinstance(arg, a.Reshape) else self.expression(arg))
            return ", ".join(keys)
        finally:
            self.index_target = previous


    def call(self, node, outputs=1):
        callee = node.n_name if isinstance(node, a.Function_Call) else node.n_ident
        name = str(callee)
        if name == "fullfile" and self.asset_path is not None and node.l_args and name not in self.locals:
            root, *parts = node.l_args
            if isinstance(root, a.Reference) and str(root.n_ident) == "fileparts" and len(root.l_args) == 1:
                filename = root.l_args[0]
                if isinstance(filename, a.Reference) and str(filename.n_ident) == "mfilename":
                    for builtin in ("fullfile", "fileparts", "mfilename"):
                        if (builtin in self.locals or builtin in self.nested
                                or self.resolve is not None and self.resolve(builtin, None) is not None):
                            fail(node, "semantic", "source-relative assets require the MATLAB path builtins")
                    literals = (a.String_Literal, a.Char_Array_Literal)
                    if (outputs != 1 or len(filename.l_args) != 1
                            or not isinstance(filename.l_args[0], literals)
                            or filename.l_args[0].t_string.value != "fullpath"
                            or len(parts) < 2 or any(not isinstance(part, literals) for part in parts)
                            or parts[0].t_string.value != "assets"):
                        fail(node, "semantic", "source-relative assets require literal assets/ path components")
                    bundled = self.asset_path(node, [part.t_string.value for part in parts])
                    string_result = any(isinstance(part, a.String_Literal) for part in parts)
                    return f"_m_paths.bundled_asset(__file__, {bundled!r}, string_result={string_result!r})"
        if (name == "clear" and isinstance(node, a.Function_Call) and node.variant == "command"
                and name not in self.locals and name not in self.targets and name not in self.links
                and (self.resolve is None or self.resolve(name, None) is None)):
            args = node.l_args
            if (outputs or len(args) != 1 or not isinstance(args[0], a.Char_Array_Literal)
                    or args[0].t_string.value not in self.scoped_cleanup):
                fail(node, "semantic", "clear requires a known function-local cleanup variable")
            return f"_m_cleanup.run({args[0].t_string.value!r})"
        if name == "labkit.app.view.Snapshot" and node.l_args:
            fail(node, "semantic", "Snapshot constructor takes no inputs")
        simple = {"include": "snapshot_include", "windowSubtitle": "snapshot_subtitle"}
        options_by_method = {"renderPlot": ("ViewRevision", "WindowRequest"),
                             "tableData": ("Columns", "RowNames", "ColumnEditable"),
                             "rectangle": ("ImageSize", "Enabled"), "scaleReference": ("ImageSize", "Enabled"),
                             "interval": ("ImageSize", "Enabled"), "anchorPath": ("ImageSize", "Enabled"),
                             "pairedAnchors": ("ImageSize", "Enabled"), "pointSlots": ("ImageSize", "Enabled"),
                             "regionSelection": ("ImageSize", "Enabled")}
        snapshot_methods = ("text", "enabled", "value", "choices", "limits", "tableCellSelection", "listSelection", "filePaths", "fileItemStatuses", *simple, *options_by_method)
        if (isinstance(callee, a.Selection)
                and (snapshot_expression(callee.n_prefix, self.snapshots)
                     or isinstance(callee.n_prefix, a.Reference)
                     and str(callee.n_field) in snapshot_methods)):
            method = str(callee.n_field)
            if method in simple:
                if outputs != 1 or len(node.l_args) != 1 or isinstance(node.l_args[0], a.Name_Value_Pair):
                    fail(node, "semantic", f"Unsupported Snapshot.{method} signature")
                receiver = self.expression(callee.n_prefix)
                argument = self.expression(node.l_args[0])
                return f"_m_snapshot.{simple[method]}({receiver}, {argument})"
            if method not in snapshot_methods:
                fail(node, "semantic", f"unlinked Snapshot operation {method}")
            count = 1 if method == "regionSelection" else 2
            fixed, options = node.l_args[:count], node.l_args[count:]
            if outputs != 1 or len(fixed) != count or any(isinstance(arg, a.Name_Value_Pair) for arg in fixed):
                fail(node, "semantic", f"Unsupported Snapshot.{method} signature")
            remaining = iter(options)
            keyword_values = {}
            for option in remaining:
                if isinstance(option, a.Name_Value_Pair):
                    name, value = str(option.n_name), option.n_value
                elif isinstance(option, (a.String_Literal, a.Char_Array_Literal)):
                    name, value = option.t_string.value, next(remaining, None)
                    if value is None or isinstance(value, a.Name_Value_Pair):
                        fail(option, "semantic", f"Snapshot.{method} requires paired Name-Value arguments")
                else:
                    fail(option, "semantic", f"Snapshot.{method} requires literal option names")
                if name not in options_by_method.get(method, ()):
                    fail(option, "semantic", f"Unknown Snapshot.{method} option {name}")
                if name in keyword_values:
                    fail(option, "semantic", f"Duplicate Snapshot.{method} option {name}")
                keyword_values[name] = value
            editable = keyword_values.get("ColumnEditable")
            if isinstance(editable, a.Number_Literal):
                fail(editable, "semantic", "Snapshot ColumnEditable must be a logical scalar or row",
                     code="invalid-snapshot-column-editable")
            receiver = self.expression(callee.n_prefix)
            args = [receiver, repr(method), *(self.expression(arg) for arg in fixed)]
            if method == "regionSelection":
                args.append("None")
            args.extend(f"{name}={self.expression(value)}" for name, value in keyword_values.items())
            return f"_m_snapshot.snapshot_operation({', '.join(args)})"
        if (self.context and isinstance(callee, a.Selection)
                and isinstance(callee.n_prefix, a.Identifier)
                and ident(callee.n_prefix) == self.context):
            method = str(callee.n_field)
            if method in ("chooseOption", "chooseInputFile", "chooseOutputFile",
                          "chooseInputFolder", "chooseOutputFolder"):
                count = 1 if method.endswith("Folder") else 2
                fixed, options = node.l_args[:count], node.l_args[count:]
                allowed = ("Title", "DefaultChoice", "CancelChoice") if method == "chooseOption" else ()
                if (outputs > 1 or len(fixed) != count or any(isinstance(arg, a.Name_Value_Pair) for arg in fixed)
                        or any(not isinstance(arg, a.Name_Value_Pair) or str(arg.n_name) not in allowed
                               for arg in options)):
                    fail(node, "semantic", f"Unsupported CallbackContext.{method} signature")
                names = [str(option.n_name) for option in options]
                if len(names) != len(set(names)):
                    fail(node, "semantic", f"Duplicate CallbackContext.{method} option")
                args = [self.context, repr(method), *(self.expression(arg) for arg in fixed)]
                args.extend(f"{name}={self.expression(option.n_value)}"
                            for name, option in zip(names, options, strict=True))
                return f"_m_callback.dialog_context({', '.join(args)})"
            if method == "log":
                fixed = node.l_args[:3]
                options = node.l_args[3:]
                if (outputs or len(fixed) != 3 or any(isinstance(arg, a.Name_Value_Pair) for arg in fixed)
                        or any(not isinstance(arg, a.Name_Value_Pair) or str(arg.n_name) not in ("Category", "Audience", "Exception", "Attributes")
                               for arg in options)):
                    fail(node, "semantic", "unlinked CallbackContext.log option or signature")
                names = [str(option.n_name) for option in options]
                if len(names) != len(set(names)):
                    fail(node, "semantic", "duplicate CallbackContext.log option")
                args = [self.context, *(self.expression(arg) for arg in fixed)]
                args.extend(f"{name}={self.expression(option.n_value)}"
                            for name, option in zip(names, options, strict=True))
                return f"_m_callback.log_context({', '.join(args)})"
            if method == "postEvent":
                if outputs or len(node.l_args) != 2 or not isinstance(node.l_args[1], a.Function_Pointer):
                    fail(node, "semantic", "postEvent requires a semantic ID and a fixed state update handle")
                event, update = node.l_args
                name = str(update.n_name)
                target = self.resolve(name, 1) if self.resolve and name not in self.locals and name not in self.nested else None
                if target is None or target[1] != 1 or not target[0].startswith("_linked_"):
                    fail(update, "semantic", "postEvent update must be a linked state/context function")
                callback = f"_m_runtime.NestedFunction({target[0]}, 1)"
                return f"_m_callback.post_context({self.context}, {self.expression(event)}, {callback})"
            resource_signatures = {
                "setResource": (3, 0), "getResource": (1, 1), "removeResource": (1, 0),
            }
            if method in resource_signatures:
                count, arity = resource_signatures[method]
                if (outputs > arity or len(node.l_args) != count
                        or any(isinstance(arg, a.Name_Value_Pair) for arg in node.l_args)):
                    fail(node, "semantic", f"Unsupported CallbackContext.{method} signature")
                args = [self.context, repr(method)]
                args.extend(self.expression(arg, lambda_outputs=0 if index == 2 else 1)
                            for index, arg in enumerate(node.l_args))
                return f"_m_callback.resource_context({', '.join(args)}, clone=_m_runtime.clone)"
            if method not in ("alert", "inform"):
                fail(node, "semantic", f"unlinked CallbackContext operation {method}")
            if outputs or len(node.l_args) != 2 or any(isinstance(arg, a.Name_Value_Pair) for arg in node.l_args):
                fail(node, "semantic", f"CallbackContext.{method} requires two inputs and no output")
            message, title = (self.expression(arg) for arg in node.l_args)
            return f"_m_callback.notify_context({self.context}, {method!r}, {message}, {title})"
        if name in self.nested and name not in self.locals:
            target, arity = self.nested[name]
            args = ", ".join(self.expression(arg) for arg in node.l_args)
            return f"_m_runtime.invoke_nested(_m_runtime.NestedFunction({target}, {arity}), {outputs}, {args})"
        head = callee
        while isinstance(head, (a.Selection, a.Dynamic_Selection, a.Reference, a.Cell_Reference)):
            head = head.n_ident if isinstance(head, (a.Reference, a.Cell_Reference)) else head.n_prefix
        if isinstance(head, a.Identifier) and ident(head) in self.locals:
            if not node.l_args or outputs != 1:
                if any(isinstance(arg, a.Name_Value_Pair) for arg in node.l_args):
                    fail(node, "semantic", "Named arguments on a stored function handle are not linked")
                args = [self.expression(callee), repr(outputs)]
                args.extend(self.spread(arg) if self.is_cell_spread(arg) else self.expression(arg)
                            for arg in node.l_args)
                return f"_m_runtime.invoke_handle({', '.join(args)})"
            target = self.expression(callee)
            if len(node.l_args) == 1:
                if isinstance(node.l_args[0], a.Reshape):
                    self.features.add("Reshape")
                    return f"_m_runtime.linear_column({target})"
                return f"_m_runtime.index({target}, {self.subscripts(target, node.l_args)})"
            operation = "index2" if len(node.l_args) == 2 else "index_tensor"
            return f"_m_runtime.{operation}({target}, {self.subscripts(target, node.l_args)})"
        if (name in ("true", "false") and name not in self.targets and name not in self.links
                and (self.resolve is None or self.resolve(name, None) is None)):
            if (outputs != 1 or len(node.l_args) > 32 or any(
                    isinstance(arg, (a.Name_Value_Pair, a.String_Literal, a.Char_Array_Literal))
                    for arg in node.l_args)):
                fail(node, "semantic", f"Unsupported logical array constructor: {name}")
            args = [repr(name == "true"), *(self.expression(arg) for arg in node.l_args)]
            return f"_m_runtime.logical_matrix({', '.join(args)})"
        if (name in ("writecell", "writetable", "writematrix", "mkdir") and name not in self.targets and name not in self.links
                and (self.resolve is None or self.resolve(name, None) is None)):
            target, count = {"writecell": ("_m_runtime.write_csv_cells", 2),
                             "writetable": ("_m_runtime.write_csv_table", 2),
                             "writematrix": ("_m_runtime.write_csv_matrix", 2),
                             "mkdir": ("_m_paths.make_directory", 1)}[name]
            if (outputs > (3 if name == "mkdir" else 0) or len(node.l_args) != count
                    or any(isinstance(arg, a.Name_Value_Pair) for arg in node.l_args)):
                fail(node, "semantic", f"Unsupported {name} signature")
            args = ", ".join(self.expression(arg) for arg in node.l_args)
            if name == "mkdir" and outputs:
                result = f"{target}({args}, outputs={outputs})"
                return result + "[0]" if outputs == 1 else result
            return f"{target}({args})"
        guide_options = ("HitTest", "PickableParts", "Color", "LineWidth", "LabelHorizontalAlignment",
                         "LabelVerticalAlignment", "HandleVisibility", "DisplayName", "Tag", "LabelOrientation")
        plot_helpers = {
            "legend": ("graphics_legend", 1, 1, ("Interpreter", "Location", "Box", "AutoUpdate",
                                                      "Orientation", "NumColumns", "FontSize")),
            "set": ("graphics_set", 1, 0, ("XData", "YData", "LineWidth", "Marker", "MarkerSize", "Color", "Units")),
            "imagesc": ("graphics_scaled_image", 2, 1, ()),
            "clim": ("graphics_set_color_limits", 2, 0, ()),
            "colormap": ("graphics_colormap", 1, 1, ()),
            "surface": ("graphics_surface", 5, 1, ("DisplayName",)),
            "view": ("graphics_view", 3, 0, ()),
            "colorbar": ("graphics_colorbar", 1, 1, ()),
            "image": ("graphics_image", 1, 1, ("CData", "XData", "YData", "HitTest", "PickableParts", "CDataMapping")),
            "box": ("graphics_box", 2, 0, ()),
            "rectangle": ("graphics_rectangle", 1, 1, ("Position", "Curvature", "EdgeColor", "LineWidth", "LineStyle", "Tag", "HitTest", "PickableParts", "HandleVisibility")),
            "patch": ("graphics_patch", 4, 1, ("FaceAlpha", "EdgeColor", "HandleVisibility", "HitTest", "PickableParts", "DisplayName", "Tag")),
            "uistack": ("graphics_stack", 2, 0, ()),
            "plot": ("graphics_plot", 3, 1, ("LineWidth", "Color", "Tag", "MarkerFaceColor",
                                             "MarkerEdgeColor", "MarkerSize", "HandleVisibility", "DisplayName", "Visible", "Marker", "LineStyle", "HitTest", "PickableParts", "Clipping")),
            "line": ("graphics_line", 3, 1, ("Color", "LineWidth", "LineStyle", "HandleVisibility", "HitTest")),
            "boxchart": ("graphics_boxchart", 3, 1,
                         ("BoxWidth", "BoxFaceColor", "BoxFaceAlpha", "BoxEdgeColor", "BoxMedianLineColor",
                          "WhiskerLineColor", "MarkerStyle", "MarkerColor", "LineWidth", "HitTest", "DisplayName")),
            "scatter": ("graphics_scatter", 3, 1, ("MarkerFaceAlpha", "MarkerEdgeColor", "MarkerEdgeAlpha", "LineWidth", "HitTest", "DisplayName")),
            "area": ("graphics_area", 3, 1, ("FaceColor", "EdgeColor", "FaceAlpha", "LineWidth", "DisplayName")),
            "bar": ("graphics_bar", 2, 1, ("FaceColor", "EdgeColor", "FaceAlpha", "LineWidth", "HitTest", "DisplayName")),
            "barh": ("graphics_bar_horizontal", 2, 1, ("FaceColor", "EdgeColor", "FaceAlpha", "LineWidth", "HitTest", "DisplayName")),
            "xticks": ("graphics_axis_property", 2, 0, ()),
            "yticks": ("graphics_axis_property", 2, 0, ()),
            "xticklabels": ("graphics_axis_property", 2, 0, ()),
            "yticklabels": ("graphics_axis_property", 2, 0, ()),
            "errorbar": ("graphics_errorbar", 4, 1, ("LineWidth", "Color", "Marker", "MarkerSize", "LineStyle", "CapSize", "DisplayName")),
            "xline": ("graphics_guide", 2, 1, guide_options),
            "yline": ("graphics_guide", 2, 1, guide_options),
            "axis": ("graphics_axis_mode", 2, 0, ()),
            "labkit.app.plot.fitAxesToGraphics": ("graphics_fit_axes", 1, 1, ("Padding", "EqualDataUnits")),
            "labkit.app.plot.clearAxes": ("graphics_clear_axes", 1, 0, ("ResetScale", "ClearLegend")),
            "labkit.app.plot.showMessage": ("graphics_show_message", 2, 1, ("Title", "Color")),
            "text": ("graphics_annotation", 4, 1,
                     ("Units", "HorizontalAlignment", "VerticalAlignment", "Interpreter", "Color",
                      "BackgroundColor", "Margin", "HandleVisibility", "Clipping", "HitTest", "PickableParts", "FontWeight", "FontSize", "FontName", "Rotation", "Tag")),
        }
        if name == "area" and len(node.l_args) == 1:
            del plot_helpers["area"]
        if (name in plot_helpers and name not in self.targets and name not in self.links
                and (self.resolve is None or self.resolve(name, None) is None)):
            if name in ("xticks", "yticks") and len(node.l_args) == 1 and outputs == 1:
                return f"{self.expression(node.l_args[0])}[{(name[0].upper()+'Tick')!r}]"
            if name == "view" and len(node.l_args) == 2 and isinstance(node.l_args[1], a.Number_Literal) and literal_number(node.l_args[1], "semantic") == 2:
                return f"_m_runtime.graphics_view({self.expression(node.l_args[0])}, 0, 90)"
            helper, fixed, arity, option_names = plot_helpers[name]
            if outputs > arity or len(node.l_args) < fixed or any(
                    isinstance(arg, a.Name_Value_Pair) for arg in node.l_args[:fixed]):
                fail(node, "semantic", f"Unsupported {name} signature")
            if name == "imagesc" and len(node.l_args) not in (2, 3, 4):
                fail(node, "semantic", "imagesc requires raster data, optional color limits, or coordinate endpoints")
            if name == "view" and len(node.l_args) != 3:
                fail(node, "semantic", "view requires axes, azimuth and elevation")
            if name == "colormap" and len(node.l_args) not in (1, 2):
                fail(node, "semantic", "colormap requires axes and an optional RGB map")
            if name == "clim" and len(node.l_args) != 2:
                fail(node, "semantic", "clim requires axes and a color-limit pair")
            args = []
            for arg in node.l_args:
                if isinstance(arg, a.Name_Value_Pair):
                    key = ident(arg.n_name)
                    if key not in option_names:
                        fail(arg, "semantic", f"Unsupported {name} option {key}")
                    args.extend((repr(key), self.expression(arg.n_value)))
                else:
                    args.append(self.expression(arg))
            if helper == "graphics_axis_property":
                if len(args) != 2:
                    fail(node, "semantic", f"{name} requires axes and one value")
                prop = name[0].upper() + ("TickLabel" if name.endswith("labels") else "Tick")
                args.insert(1, repr(prop))
            if name in ("xline", "yline"):
                args.insert(1, repr(name[0]))
            return f"_m_runtime.{helper}({', '.join(args)})"
        axis_labels = {"title": "title", "xlabel": "x_label", "ylabel": "y_label", "zlabel": "z_label"}
        graphics = {**{key: ("graphics_text", value) for key, value in axis_labels.items()},
                    "grid": ("graphics_mode", "grid"),
                    "hold": ("graphics_mode", "held"), "xlim": ("graphics_limits", "x_bounds"),
                    "ylim": ("graphics_limits", "y_bounds")}
        if ((name in graphics or name in ("cla", "delete", "disableDefaultInteractivity", "yyaxis"))
                and name not in self.targets and name not in self.links
                and (self.resolve is None or self.resolve(name, None) is None)):
            if name in ("xlim", "ylim") and outputs == 1 and len(node.l_args) == 1 and not isinstance(
                    node.l_args[0], a.Name_Value_Pair):
                axis = self.expression(node.l_args[0])
                return f"_m_runtime.graphics_get_limits({axis}, {graphics[name][1]!r})"
            style_options = ("Interpreter", "FontSize", "FontName", "FontWeight")
            if name == "title":
                style_options += ("HorizontalAlignment",)
            args = []
            for arg in node.l_args:
                if isinstance(arg, a.Name_Value_Pair):
                    if name not in axis_labels or ident(arg.n_name) not in style_options:
                        fail(arg, "semantic", f"Unsupported graphics option for {name}")
                    args.extend((repr(ident(arg.n_name)), self.expression(arg.n_value)))
                else:
                    args.append(self.expression(arg))
            if outputs:
                fail(node, "semantic", f"Unsupported graphics call signature: {name}")
            label_options = name in axis_labels and len(args) >= 2 and len(args) % 2 == 0
            if name in graphics and (len(args) == 2 or label_options):
                function, attribute = graphics[name]
                return f"_m_runtime.{function}({args[0]}, {attribute!r}, {', '.join(args[1:])})"
            if (name == "cla" and len(args) == 2 and isinstance(node.l_args[1], (a.String_Literal, a.Char_Array_Literal))
                    and node.l_args[1].t_string.value == "reset"):
                return f"_m_runtime.graphics_reset({args[0]})"
            if name == "cla" and len(args) == 1:
                return f"_m_runtime.graphics_clear_active({args[0]})"
            if name == "delete" and len(args) == 1:
                return f"_m_runtime.delete({args[0]})"
            if name == "disableDefaultInteractivity" and len(args) == 1:
                return f"_m_runtime.disable_default_interactivity({args[0]})"
            if name == "yyaxis" and len(args) == 2:
                return f"_m_runtime.graphics_select_y({', '.join(args)})"
            fail(node, "semantic", f"Unsupported graphics call signature: {name}")
        if (name in ("single", "int8", "uint8", "int16", "uint16", "int32", "uint32", "uint64")
                and name not in self.targets and name not in self.links
                and (self.resolve is None or self.resolve(name, None) is None)):
            if len(node.l_args) != 1 or outputs > 1 or isinstance(node.l_args[0], a.Name_Value_Pair):
                fail(node, "semantic", f"{name} links a one-input numeric conversion")
            return f"_m_runtime.cast_numeric({self.expression(node.l_args[0])}, {name!r})"
        if (name in ("fft2", "ifft2", "ind2sub") and name not in self.targets and name not in self.links
                and (self.resolve is None or self.resolve(name, None) is None)):
            count = len(node.l_args)
            if any(isinstance(arg, a.Name_Value_Pair) for arg in node.l_args):
                fail(node, "semantic", f"Unsupported named arguments for {name}")
            args = ", ".join(self.expression(arg) for arg in node.l_args)
            if name == "ind2sub":
                if count != 2 or outputs not in (2, 3):
                    fail(node, "semantic", "ind2sub links dimensions, indices and two or three outputs")
                return f"_m_numeric.linear_subscripts({args}, outputs={outputs})"
            if (name == "ifft2" and count in (2, 4) and outputs == 1
                    and isinstance(node.l_args[-1], (a.String_Literal, a.Char_Array_Literal))
                    and node.l_args[-1].t_string.value == "symmetric"):
                args = ", ".join(self.expression(arg) for arg in node.l_args[:-1])
                return f"_m_numeric.fft_matrix({args}, inverse=True).real"
            if count not in (1, 3) or outputs > 1:
                fail(node, "semantic", f"{name} links a matrix with optional output dimensions")
            return f"_m_numeric.fft_matrix({args}, inverse={name == 'ifft2'!r})"
        if (name == "svd" and name not in self.targets and name not in self.links
                and (self.resolve is None or self.resolve(name, None) is None)):
            if len(node.l_args) not in (1, 2) or outputs > 3 or any(isinstance(arg, a.Name_Value_Pair) for arg in node.l_args):
                fail(node, "semantic", "svd links a matrix, optional economy mode and up to three outputs")
            args = ", ".join(self.expression(arg) for arg in node.l_args)
            return f"_m_runtime.singular_values({args}, outputs={outputs})"
        if name == "ismember" and outputs == 2:
            target, arity = "_m_runtime.member_locations", 2
        elif name == "unique" and outputs == 3:
            target, arity = "_m_runtime.unique_groups", 3
        elif name == "unique" and outputs == 2:
            target, arity = "_m_runtime.unique_with_indices", 2
        elif name == "sort" and outputs == 2:
            target, arity = "_m_runtime.sort_vector_with_indices", 2
        elif name in self.links:
            target, arity = self.links[name]
        elif name in self.targets:
            target, arity = name, self.targets[name]
        else:
            contextual_arguments = [index for index, arg in enumerate(node.l_args)
                                    if self.context and isinstance(arg, a.Identifier)
                                    and ident(arg) == self.context]
            if len(contextual_arguments) > 1:
                fail(node, "semantic", f"multiple CallbackContext arguments for {name}")
            slot = contextual_arguments[0] if contextual_arguments else None
            resolved = self.resolve(name, slot, node) if self.resolve else None
            target, arity = resolved or (BUILTINS.get(name), {"uniquetol": 3, "incenter": 2, "pcg": 2, "bicgstab": 2, "centroid": 2, "boundary": 2, "boundingbox": 2, "fileparts": 3, "meshgrid": 2, "sortrows": 2, "xcorr": 2}.get(name, 1))
        if target == "_m_video.read_video" and name == "read" and len(node.l_args) == 3:
            precision = node.l_args[2]
            if not isinstance(precision, (a.Char_Array_Literal, a.String_Literal)) or precision.t_string.value != "uint8":
                fail(precision, "semantic", "serial read links explicit uint8 precision")
            target = "_m_serial.read_bytes"
        if target == "_m_image_files.read_image" and outputs in (2, 3):
            if len(node.l_args) != 1:
                fail(node, "semantic", "imread requires one file path")
            return f"{target}({self.expression(node.l_args[0])}, outputs={outputs})"
        if target == "_m_paths.replace_file" and outputs in (1, 2):
            args = ", ".join(self.expression(arg) for arg in node.l_args)
            return f"{target}({args}, outputs={outputs})"
        if target == "_m_background.fetch_outputs":
            if len(node.l_args) != 1:
                fail(node, "semantic", "fetchOutputs requires one future")
            return f"{target}({self.expression(node.l_args[0])}, outputs={outputs})"
        if target in ("_m_serial.write_bytes", "_m_serial.flush", "_m_background.send",
                      "_m_background.cancel", "_m_background.pause"):
            arity = 0
        if target == "_m_runtime.function_input_count":
            if outputs > 1 or len(node.l_args) > 1 or any(isinstance(arg, a.Name_Value_Pair) for arg in node.l_args):
                fail(node, "semantic", "nargin links the current call or one function handle")
            return f"_m_runtime.function_input_count({self.expression(node.l_args[0])})" if node.l_args else "_m_nargin"
        if target == "_m_runtime.map_keys" and (outputs != 1 or len(node.l_args) != 1
                or isinstance(node.l_args[0], a.Name_Value_Pair)):
            fail(node, "semantic", "keys requires one Map and one output")
        if target == "_m_runtime.map_remove" and (outputs or len(node.l_args) != 2 or any(
                isinstance(arg, a.Name_Value_Pair) for arg in node.l_args)):
            fail(node, "semantic", "remove requires a Map and keys without outputs")
        if target is None and name == "narginchk":
            if outputs or len(node.l_args) != 2 or any(isinstance(arg, a.Name_Value_Pair) for arg in node.l_args):
                fail(node, "semantic", "narginchk requires two bounds and no output")
            limits = ", ".join(self.expression(arg) for arg in node.l_args)
            return f"_m_runtime.check_nargin(_m_nargin, {limits})"
        if target is None and name in AXES_INTERACTIONS:
            if outputs != 1 or node.l_args:
                fail(node, "semantic", f"{name} links its zero-input constructor")
            return f"_m_runtime.AxisInteraction({AXES_INTERACTIONS[name]!r})"
        if target is None and name == "sscanf":
            args = node.l_args
            if (outputs != 1 or len(args) != 2
                    or not isinstance(args[1], (a.Char_Array_Literal, a.String_Literal))
                    or not re.fullmatch(r"%f[ A-Za-z]*", args[1].t_string.value)):
                fail(node, "semantic", "sscanf links a single %f conversion and optional literal suffix")
            return f"_m_runtime.scan_float({self.expression(args[0])}, {args[1].t_string.value[2:]!r})"
        if target == "_m_paths.exists":
            args = node.l_args
            if (outputs == 1 and len(args) == 2
                    and all(isinstance(arg, (a.String_Literal, a.Char_Array_Literal)) for arg in args)
                    and args[1].t_string.value == "var" and args[0].t_string.value.isidentifier()):
                local = ident(args[0].t_string.value)
                if local not in self.locals:
                    return "0"
                return f"(1 if locals().get({local!r}, _m_runtime.MISSING) is not _m_runtime.MISSING else 0)"
            if (outputs != 1 or len(args) != 2 or not isinstance(args[1], (a.String_Literal, a.Char_Array_Literal))
                    or args[1].t_string.value not in ("file", "dir")):
                fail(node, "semantic", "Only file and directory path checks are supported",
                     code="unsupported-exist-mode", symbol=name)
            if (args[1].t_string.value == "file" and isinstance(args[0], (a.String_Literal, a.Char_Array_Literal))
                    and args[0].t_string.value == "parula"):
                return "2"
        if target is None and name == "isMATLABReleaseOlderThan":
            args = node.l_args
            if (outputs != 1 or len(args) != 1 or not isinstance(args[0], a.String_Literal)
                    or args[0].t_string.value not in ("R2023a", "R2025a")):
                fail(node, "semantic", 'Expected a supported literal release (R2023a or R2025a)')
            # The staged export supports the SVG and figure padding introduced in R2025a.
            return "False"
        if target is None and name == "get":
            if (outputs != 1 or len(node.l_args) != 2
                    or any(isinstance(arg, a.Name_Value_Pair) for arg in node.l_args)):
                fail(node, "semantic", "get requires a graphics handle, property name and one output")
            root, prop = node.l_args
            if isinstance(root, a.Identifier) and str(root) == "groot" and "groot" not in self.locals:
                if (not isinstance(prop, (a.String_Literal, a.Char_Array_Literal))
                        or prop.t_string.value.casefold() not in ("screenpixelsperinch", "defaultfigurevisible")
                        or "groot" in self.nested
                        or self.resolve is not None and self.resolve("groot", None) is not None):
                    fail(node, "semantic", "get(groot, ...) links only literal display DPI and figure visibility properties")
                return f"_m_runtime.graphics_root_property({prop.t_string.value.casefold()!r})"
            return f"_m_runtime.graphics_get_property({self.expression(root)}, {self.expression(prop)})"
        if target is None:
            if name == "assignin":
                args = node.l_args
                if (outputs or not self.event_callback or not self.context or len(args) != 3
                        or not all(isinstance(arg, (a.String_Literal, a.Char_Array_Literal)) for arg in args[:2])
                        or args[0].t_string.value != "base"
                        or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,62}", args[1].t_string.value)
                        or not isinstance(args[2], a.Identifier) or ident(args[2]) not in self.locals
                        or ident(args[2]) == self.context):
                    fail(node, "semantic", "Variable export requires a callback, literal base workspace, "
                         "fixed variable name and local data", code="matlab-workspace-required", symbol=name)
                return (f"_m_callback.export_variable({self.context}, {args[1].t_string.value!r}, "
                        f"{self.expression(args[2])}, _m_mat.save_mat)")
            fail(node, "semantic", f"unlinked call {name}", code="unlinked-call", symbol=name)
        if target in ("_m_numeric.incomplete_beta", "_m_numeric.inverse_incomplete_beta") and (
                len(node.l_args) != 3 or any(isinstance(arg, a.Name_Value_Pair) for arg in node.l_args)):
            fail(node, "semantic", f"{name} links three scalar inputs")
        if target == "_m_runtime.cell_to_matrix" and (
                outputs != 1 or len(node.l_args) != 1 or isinstance(node.l_args[0], a.Name_Value_Pair)):
            fail(node, "semantic", "cell2mat requires one cell array and one output")
        if target == "_m_runtime.InputParser" and (outputs != 1 or node.l_args):
            fail(node, "semantic", "inputParser requires no constructor arguments")
        if target == "_m_runtime.validate_attributes" and (
                outputs or len(node.l_args) not in (3, 4, 5)
                or any(isinstance(arg, a.Name_Value_Pair) for arg in node.l_args)):
            fail(node, "semantic", "validateattributes links classes, attributes and optional diagnostic names")
        if target in ("_m_reduce.minimum", "_m_reduce.maximum") and outputs == 2:
            if len(node.l_args) not in (1, 3) or any(isinstance(arg, a.Name_Value_Pair) for arg in node.l_args):
                fail(node, "semantic", "Indexed extrema link an input and optionally an empty value and dimension")
            args = ", ".join(self.expression(arg) for arg in node.l_args)
            return f"_m_reduce.indexed_extremum({args}, high={target.endswith('maximum')!r})"
        if target == "_m_runtime.find" and outputs in (2, 3):
            args = ", ".join(self.expression(arg) for arg in node.l_args)
            return f"_m_runtime.find({args}, outputs={outputs})"
        if target == "_m_runtime.size" and outputs > 1:
            if not node.l_args or any(isinstance(arg, a.Name_Value_Pair) for arg in node.l_args):
                fail(node, "semantic", "size requires an array and optional positional dimension indices")
            args = ", ".join(self.expression(arg) for arg in node.l_args)
            return f"_m_runtime.size({args}, outputs={outputs})"
        if target == "_m_runtime.array_fun" and outputs > 1:
            if not node.l_args or not isinstance(node.l_args[0], (a.Lambda_Function, a.Function_Pointer)):
                fail(node, "semantic", "Expected a function handle for multiple arrayfun outputs")
            callback = self.expression(node.l_args[0], lambda_outputs=outputs)
            args = [callback]
            for arg in node.l_args[1:]:
                if isinstance(arg, a.Name_Value_Pair):
                    if str(arg.n_name) != "UniformOutput":
                        fail(arg, "semantic", "Unsupported arrayfun option")
                    args.append(f"UniformOutput={self.expression(arg.n_value)}")
                else:
                    args.append(self.expression(arg))
            args.append(f"_outputs={outputs}")
            return f"_m_runtime.array_fun({', '.join(args)})"
        if target == "_m_numeric.fill_missing" and len(node.l_args) != 4:
            fail(node, "semantic", "fillmissing links linear vector interpolation with nearest endpoints")
        if target == "_m_runtime.sort_rows":
            if len(node.l_args) not in (1, 2) or outputs > 2 or any(
                    isinstance(arg, a.Name_Value_Pair) for arg in node.l_args):
                fail(node, "semantic", "sortrows links a matrix and optional signed column vector")
            args = ", ".join(self.expression(arg) for arg in node.l_args)
            return f"_m_runtime.sort_rows({args}, outputs={outputs})"
        if target == "_m_runtime.read_cells" and not node.l_args:
            fail(node, "semantic", "readcell requires a file path")
        if target in ("_m_timer.start_timer", "_m_timer.stop_timer") and (
                outputs or len(node.l_args) != 1 or isinstance(node.l_args[0], a.Name_Value_Pair)):
            fail(node, "semantic", f"{name} requires one timer and no outputs")
        option_names = {
            "_m_runtime.read_csv_table": {"TextType", "VariableNamingRule", "FileType", "CommentStyle"},
            "_m_runtime.read_text_lines": {"EmptyLineRule"},
            "_m_timer.fixed_spacing_timer": {"ExecutionMode", "BusyMode", "Period", "StartDelay", "TimerFcn"},
        }
        if target in option_names:
            fixed_count = 0 if target == "_m_timer.fixed_spacing_timer" else 1
            fixed, rest = node.l_args[:fixed_count], node.l_args[fixed_count:]
            if (outputs != 1 or len(fixed) != fixed_count
                    or any(isinstance(arg, a.Name_Value_Pair) for arg in fixed)):
                fail(node, "semantic", f"{name} requires one output and valid positional inputs")
            options = {}
            remaining = iter(rest)
            for option in remaining:
                if isinstance(option, a.Name_Value_Pair):
                    key, value = ident(option.n_name), option.n_value
                elif isinstance(option, (a.String_Literal, a.Char_Array_Literal)):
                    key, value = option.t_string.value, next(remaining, None)
                else:
                    fail(option, "semantic", f"{name} options require literal names")
                if (key not in option_names[target] or key in options or value is None
                        or isinstance(value, a.Name_Value_Pair)):
                    fail(option, "semantic", f"Unsupported {name} option {key}")
                if key == "TimerFcn" and (not isinstance(value, a.Lambda_Function)
                        or len(value.l_parameters) != 2 or str(value.l_parameters[-1]) != "~"):
                    fail(value, "semantic", "TimerFcn must accept source and ignore the event argument")
                options[key] = self.expression(value, lambda_outputs=0 if key == "TimerFcn" else 1)
            rendered = [*(self.expression(arg) for arg in fixed),
                        *(f"{key}={value}" for key, value in options.items())]
            return f"{target}({', '.join(rendered)})"
        if target == "_m_runtime.logical_reduce":
            if not 1 <= len(node.l_args) <= 2:
                fail(node, "semantic", f"{name} requires values and an optional dimension")
            args = ", ".join(self.expression(arg) for arg in node.l_args)
            return f"_m_runtime.logical_reduce({name!r}, {args})"
        if target == "_m_reduce.cumulative":
            if (outputs != 1 or not 1 <= len(node.l_args) <= 2
                    or any(isinstance(arg, a.Name_Value_Pair) for arg in node.l_args)
                    or isinstance(node.l_args[-1], (a.String_Literal, a.Char_Array_Literal))):
                fail(node, "semantic", f"{name} links one output with an optional dimension")
            args = ", ".join(self.expression(arg) for arg in node.l_args)
            return f"_m_reduce.cumulative({name!r}, {args})"
        if target in ("_m_numeric.cumulative_max", "_m_numeric.cumulative_min") and (outputs != 1 or not 1 <= len(node.l_args) <= 3
                or any(isinstance(arg, a.Name_Value_Pair) for arg in node.l_args)):
            fail(node, "semantic", "cummax links one output with optional dimension and NaN mode")
        if target == "_m_numeric.filter_values" and (outputs > 1 or not 3 <= len(node.l_args) <= 4):
            fail(node, "semantic", "filter requires coefficients, data, optional initial state and one output")
        if target == "_m_runtime.values_equal":
            if len(node.l_args) < 2 or outputs > 1:
                fail(node, "semantic", f"{name} requires at least two values and at most one output")
            args = ", ".join(self.spread(arg) if self.is_cell_spread(arg) else self.expression(arg)
                             for arg in node.l_args)
            return f"_m_runtime.values_equal({args}, missing_equal={name == 'isequaln'!r})"
        if target == "_m_runtime.assert_condition" and (outputs or not node.l_args):
            fail(node, "semantic", "assert requires a condition and no output")
        if target == "_m_runtime.graphics_find" and any(isinstance(arg, a.Name_Value_Pair) for arg in node.l_args):
            args = []
            for arg in node.l_args:
                if isinstance(arg, a.Name_Value_Pair):
                    args.extend([repr(str(arg.n_name)), self.expression(arg.n_value)])
                else:
                    args.append(self.expression(arg))
            return f"_m_runtime.graphics_find({', '.join(args)})"
        if target == "_m_numeric.gradient":
            if outputs == 3 and len(node.l_args) == 4:
                args = ", ".join(self.expression(arg) for arg in node.l_args)
                return f"_m_numeric.volume_gradient({args})"
            if outputs not in (1, 2) or len(node.l_args) != 1 or isinstance(node.l_args[0], a.Name_Value_Pair):
                fail(node, "semantic", "gradient links one numeric array and one or two outputs")
            return f"_m_numeric.gradient({self.expression(node.l_args[0])}, outputs={outputs})"
        if target == "_linked_app_definition_metadata" and node.l_args:
            fail(node, "semantic", "the App definition metadata requires no inputs")
        if target == "_m_runtime.drawnow":
            options = tuple(arg.t_string.value for arg in node.l_args
                            if isinstance(arg, a.Char_Array_Literal))
            if (outputs or len(options) != len(node.l_args)
                    or options not in (("limitrate",), ("nocallbacks",), ("limitrate", "nocallbacks"))):
                fail(node, "semantic", "Expected drawnow limitrate or nocallbacks")
            return f"_m_runtime.drawnow(rate_limited={options[0] == 'limitrate'!r}, callbacks={'nocallbacks' not in options!r})"
        if target == "_m_mat.save_mat":
            selectors = node.l_args[1:]
            if outputs or not selectors or any(not isinstance(arg, (a.Char_Array_Literal, a.String_Literal))
                                              for arg in selectors):
                fail(node, "semantic", "save requires a destination and literal local variable names")
            names = [arg.t_string.value for arg in selectors]
            if names[-1] == "-mat":
                names.pop()
            use_fields = bool(names and names[0] == "-struct")
            if use_fields:
                if len(names) != 2:
                    fail(node, "semantic", "save -struct requires one local scalar struct")
                names = names[1:]
                selectors = selectors[1:]
            if not names or len(set(names)) != len(names):
                fail(node, "semantic", "save requires distinct named variables")
            pairs = []
            for arg, name in zip(selectors, names):
                local = f"_m_kw_{name}" if keyword.iskeyword(name) else name
                if not name.isidentifier() or not name.isascii() or not name[0].isalpha() or local not in self.locals:
                    fail(arg, "semantic", "save requires a statically bound MATLAB variable")
                if use_fields:
                    return f"_m_mat.save_mat_fields({self.expression(node.l_args[0])}, {local})"
                pairs.append(f"{name!r}: {local}")
            return f"_m_mat.save_mat({self.expression(node.l_args[0])}, {{{', '.join(pairs)}}})"
        if target == "_m_runtime.cast_numeric" and len(node.l_args) != 2:
            args = node.l_args
            if (len(args) == 3 and isinstance(args[1], (a.String_Literal, a.Char_Array_Literal))
                    and args[1].t_string.value == "like"):
                return f"_m_runtime.cast_like({self.expression(args[0])}, {self.expression(args[2])})"
            fail(node, "semantic", "cast requires a numeric class or a literal like prototype")
        if target in ("_m_mat.mat_inventory", "_m_mat.mat_details"):
            args = node.l_args
            if (outputs != 1 or len(args) < 2 or (target == "_m_mat.mat_inventory" and len(args) != 2) or
                    not isinstance(args[0], (a.Char_Array_Literal, a.String_Literal))
                    or args[0].t_string.value != "-file"):
                fail(node, "semantic", f"{name} currently requires one output and literal -file mode")
        if target == "_m_mat.load_mat" and (outputs != 1 or len(node.l_args) < 2):
            fail(node, "semantic", "load currently requires a returned struct and named variables")
        if target == "_m_runtime.open_figure" and (
                outputs != 1 or len(node.l_args) != 2
                or not isinstance(node.l_args[1], (a.String_Literal, a.Char_Array_Literal))
                or node.l_args[1].t_string.value != "invisible"):
            fail(node, "semantic", "openfig requires a FIG path, literal invisible mode and one output")
        if target == "_m_runtime.copy_graphics_object" and (len(node.l_args) != 2 or any(
                isinstance(arg, a.Name_Value_Pair) for arg in node.l_args)):
            fail(node, "semantic", "copyobj requires source graphics and one destination parent")
        if target == "_m_runtime.staged_axes" and (outputs != 1 or not node.l_args):
            fail(node, "semantic", "axes requires an explicit staged parent and one output")
        if target == "_m_runtime.save_figure" and (outputs or len(node.l_args) != 2 or any(
                isinstance(arg, a.Name_Value_Pair) for arg in node.l_args)):
            fail(node, "semantic", "savefig requires a staged figure and destination path")
        if target == "_m_runtime.is_variable_name" and (len(node.l_args) != 1 or isinstance(
                node.l_args[0], a.Name_Value_Pair)):
            fail(node, "semantic", "isvarname requires one positional value")
        if target == "_m_runtime.set_intersection":
            if (not 1 <= outputs <= 3 or len(node.l_args) not in (2, 3)
                    or any(isinstance(arg, a.Name_Value_Pair) for arg in node.l_args)):
                fail(node, "semantic", "intersect requires two vectors, optional order and one to three outputs")
            args = ", ".join(self.expression(arg) for arg in node.l_args)
            return f"_m_runtime.set_intersection({args}, outputs={outputs})"
        if target == "_m_runtime.order_fields":
            if outputs not in (1, 2) or len(node.l_args) not in (1, 2) or any(
                    isinstance(arg, a.Name_Value_Pair) for arg in node.l_args):
                fail(node, "semantic", "orderfields requires a structure, optional order and up to two outputs")
            args = ", ".join(self.expression(arg) for arg in node.l_args)
            return f"_m_runtime.order_fields({args}, outputs={outputs})"
        if target == "_m_runtime.graphics_objects" and len(node.l_args) > 2:
            fail(node, "semantic", "gobjects currently links up to two dimensions")
        if target == "_m_graphics.print_staged_figure" and (
                outputs or len(node.l_args) not in (3, 4)
                or any(isinstance(arg, a.Name_Value_Pair) for arg in node.l_args)):
            fail(node, "semantic", "print links the explicit figure, filename, device and optional resolution form")
        if target == "_m_graphics.copy_figure_image" and (outputs or not node.l_args):
            fail(node, "semantic", "copygraphics requires a target and no outputs")
        if target == "_m_runtime.floating_spacing" and len(node.l_args) > 1:
            fail(node, "semantic", "eps requires zero or one input")
        if target == "_m_runtime.datetime_now" and (
                outputs != 1 or not node.l_args or not isinstance(node.l_args[0], (a.String_Literal, a.Char_Array_Literal))
                or node.l_args[0].t_string.value != "now"):
            fail(node, "semantic", "datetime requires one output and literal now mode")
        if target == "_m_numeric.minimize_simplex" and len(node.l_args) not in (2, 3):
            fail(node, "semantic", "fminsearch requires an objective, initial values and optional settings")
        if target == "_m_runtime.decode_native_text" and (
                outputs != 1 or len(node.l_args) != 2
                or any(isinstance(arg, a.Name_Value_Pair) for arg in node.l_args)):
            fail(node, "semantic", "native2unicode links a byte vector and an explicit UTF-8 encoding")
        if target in ("_m_numeric.fit_polynomial", "_m_numeric.evaluate_polynomial"):
            count = 3 if name == "polyfit" else 2
            if (outputs != 1 or len(node.l_args) != count
                    or any(isinstance(arg, a.Name_Value_Pair) for arg in node.l_args)):
                fail(node, "semantic", f"{name} links the unscaled numeric form with one output")
        if target == "_m_numeric.matrix_rank" and (
                outputs != 1 or len(node.l_args) not in (1, 2)
                or any(isinstance(arg, a.Name_Value_Pair) for arg in node.l_args)):
            fail(node, "semantic", "rank links a real matrix and optional scalar tolerance")
        if target == "_m_numeric.minimize_bounded" and outputs == 2 and len(node.l_args) in (3, 4):
            args = ", ".join(self.expression(arg) for arg in node.l_args)
            return f"{target}({args}, outputs=2)"
        if target == "_m_numeric.minimize_bounded" and (
                outputs != 1 or len(node.l_args) not in (3, 4)
                or any(isinstance(arg, a.Name_Value_Pair) for arg in node.l_args)):
            fail(node, "semantic", "fminbnd links an objective, scalar bounds, optional settings and one or two outputs")
        if target == "_m_runtime.flip_values" and len(node.l_args) not in (1, 2):
            fail(node, "semantic", "flip requires an array and optional dimension")
        if target == "_m_sparse.dmperm":
            if len(node.l_args) != 1 or outputs not in (3, 4):
                fail(node, "semantic", "dmperm links three or four outputs for symmetric reflexive matrices")
            return f"{target}({self.expression(node.l_args[0])}, outputs={outputs})"
        if target in ("_m_numeric.dimension_grid", "_m_numeric.deal_values"):
            if outputs < 1 or len(node.l_args) not in (1, outputs):
                fail(node, "semantic", f"{name} expects one input or one per output")
            args = ", ".join(self.expression(arg) for arg in node.l_args)
            return f"{target}({args}, outputs={outputs})"
        numeric_counts = {"_m_sparse.diag": (1, 2), "_m_numeric.combinations": (2,), "_m_numeric.upper_triangle": (1, 2),
                          "_m_numeric.page_product": (2, 4), "_m_numeric.page_inverse": (1,),
                          "_m_reduce.product": (1, 2, 3),
                          "_m_np.logical_xor": (2,), "_m_np.tanh": (1,), "_m_np.arctanh": (1,)}
        if target in numeric_counts and len(node.l_args) not in numeric_counts[target]:
            fail(node, "semantic", f"Unsupported input count for {name}")
        if target == "_m_numeric.moving_window":
            if len(node.l_args) not in (2, 3) or outputs > 1:
                fail(node, "semantic", f"{name} requires an array, window and optional dimension")
            args = ", ".join(self.expression(arg) for arg in node.l_args)
            return f"{target}({name!r}, {args})"
        if target == "_m_numeric.binary_contours" and len(node.l_args) != 2:
            fail(node, "semantic", "contourc links a binary matrix and [0.5 0.5]")
        if target == "_m_numeric.cholesky_upper" and len(node.l_args) != 1:
            fail(node, "semantic", "chol requires one positive definite matrix")
        if target in ("_m_numeric.smallest", "_m_numeric.largest", "_m_numeric.eigenpairs"):
            counts = (1,) if name == "eig" else (2, 3)
            if outputs not in (1, 2) or len(node.l_args) not in counts:
                fail(node, "semantic", f"Unsupported {name} input or output count")
            args = ", ".join(self.expression(arg) for arg in node.l_args)
            return f"{target}({args}, outputs={outputs})"
        if target == "_m_numeric.random_stream" and len(node.l_args) != 3:
            fail(node, "semantic", "RandStream requires an algorithm and explicit Seed")
        if target == "_m_numeric.random_permutation" and len(node.l_args) not in (2, 3):
            fail(node, "semantic", "randperm requires an explicit stream, population and optional count")
        if target in ("_m_numeric.random_permutation", "_m_numeric.uniform_samples", "_m_numeric.integer_samples"):
            if not node.l_args or isinstance(node.l_args[0], a.Number_Literal):
                fail(node, "semantic", f"{name} requires an explicit random stream")
        if target == "_m_numeric.partition_matrix" and len(node.l_args) not in (2, 3, 4):
            fail(node, "semantic", "mat2cell links row, column and unsplit page partitions")
        if target == "_m_numeric.complex_values" and len(node.l_args) not in (1, 2):
            fail(node, "semantic", "complex requires one or two real inputs")
        if target == "_m_numeric.permute_dimensions" and len(node.l_args) != 2:
            fail(node, "semantic", "permute requires an array and a dimension order")
        if target == "_m_numeric.circular_shift" and len(node.l_args) not in (2, 3):
            fail(node, "semantic", "circshift requires an array, shift and optional dimension")
        if target == "_m_numeric.quarter_turns" and len(node.l_args) not in (1, 2):
            fail(node, "semantic", "rot90 requires an array and optional integer turn count")
        if target == "_m_numeric.linear_indices" and len(node.l_args) < 3:
            fail(node, "semantic", "sub2ind requires a size and at least two subscripts")
        if target == "_m_runtime.listfonts" and node.l_args:
            fail(node, "semantic", "listfonts links only the no-input form")
        if name == "extractBetween" and len(node.l_args) != 3:
            fail(node, "semantic", "extractBetween requires text and two numeric positions")
        if ((name in ONE_INPUT and target == BUILTINS.get(name)) or target in ("_m_runtime.bone", "_m_runtime.copper")) and len(node.l_args) != 1:
            fail(node, "semantic", f"{name} currently links one input")
        if outputs == 1 and arity == 0 and isinstance(node.n_parent, a.Lambda_Function):
            outputs = 0
        if outputs > arity:
            fail(node, "semantic", f"output contract for {name} has {arity}, requested {outputs}")
        require_unique_named_options(node.l_args, "semantic")
        args = []
        for arg in node.l_args:
            if target == "_m_runtime.vertcat":
                if isinstance(arg, a.Cell_Reference) and len(arg.l_args) == 1:
                    args.append(self.spread(arg))
                else:
                    args.append(self.concatenation_item(arg))
            elif self.is_cell_spread(arg):
                args.append(self.spread(arg))
            elif isinstance(arg, a.Name_Value_Pair):
                if target in self.variadic_targets:
                    self.features.add("Name_Value_Pair")
                    args.extend((repr(str(arg.n_name)), self.expression(arg.n_value)))
                    continue
                key = str(arg.n_name)
                if (key not in self.named_targets.get(target, ()) and name not in OPEN_NAMED_CALLS
                        and key not in TARGET_OPTIONS.get(target, ())):
                    fail(arg, "semantic", f"unlinked Name=Value contract for {name}")
                self.features.add("Name_Value_Pair")
                args.append(f"{ident(arg.n_name)}={self.expression(arg.n_value)}")
            else:
                args.append(self.expression(arg))
        if target == "_m_runtime.table" and node.l_args and all(isinstance(arg, a.Identifier) for arg in node.l_args):
            names = [str(arg) for arg in node.l_args]
            if len(set(names)) != len(names):
                fail(node, "semantic", "Implicit table variable names must be distinct")
            args.append(f"VariableNames={names!r}")
        if target.startswith("_linked_"):
            args.append(f"_m_nargout={outputs}")
        result = f"{target}({', '.join(args)})"
        if outputs == 1 and arity > 1:
            return result + "[0]"
        if 1 < outputs < arity:
            return result + f"[:{outputs}]"
        return result


def translate(source, targets, links=None):
    tree = parse(source)
    available = {str(node.n_sig.n_name): node for node in tree.l_functions}
    missing = set(targets) - available.keys()
    if missing:
        raise TranslationError(f"{source}: semantic: unknown function(s) {sorted(missing)}")
    signatures = {target: len(available[target].n_sig.l_outputs) for target in targets}
    variadic = {target for target in targets if available[target].n_sig.l_inputs
                and str(available[target].n_sig.l_inputs[-1]) == "varargin"}
    emitter = Emitter(signatures, links, variadic_targets=variadic)
    functions = [emitter.function(available[target]) for target in targets]
    imports = [f"import {module} as {alias}" for alias, module in (BASE_IMPORTS | LINKED_IMPORTS).items()]
    result = "\n\n".join(["\n".join(imports), *functions]) + "\n"
    compile(result, str(source), "exec")
    return result, sorted(emitter.features)


if __name__ == "__main__":
    source, output, *symbols = sys.argv[1:]
    if not symbols:
        raise SystemExit("Expected at least one selected function")
    text, features = translate(Path(source), symbols)
    Path(output).write_text(text)
    print(f"generated {len(symbols)} functions; {len(features)} AST forms: {', '.join(features)}")
