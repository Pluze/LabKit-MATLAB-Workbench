function out = pathPartsProbe(value)
[folder, stem, extension] = fileparts(value);
[~, base] = fileparts(value);
out = struct("folder", folder, "stem", stem, "extension", extension, ...
    "one", fileparts(value), "two", base);
end
