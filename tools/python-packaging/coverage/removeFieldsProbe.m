function out = removeFieldsProbe()
record = struct("first", 1, "drop", true, "last", 3);
modified = rmfield(record, "drop");
rows = vertcat(record, record);
vector = rmfield(rows, {'first', 'drop'});
empty = rmfield(repmat(record, 0, 1), ["last","drop"]);
try
    identifier = string(isfield(rmfield(record, "missing"), "missing"));
catch problem
    identifier = string(problem.identifier);
end
cells = cell(3, 2);
cells(2:end, 1) = num2cell(reshape([2, 4], 2, 1));
cells(1, 2) = num2cell(true);
out = struct("original", {fieldnames(record)}, "scalar", modified, ...
    "records", {vector}, "emptyFields", {fieldnames(empty)}, "identifier", identifier, "cells", {cells});
end
