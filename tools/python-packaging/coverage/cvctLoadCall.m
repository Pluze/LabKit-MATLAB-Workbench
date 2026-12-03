function [item, status] = cvctLoadCall(path, expectedKind)
[item, status] = labkit.dta.loadFile(path, expectedKind);
end
