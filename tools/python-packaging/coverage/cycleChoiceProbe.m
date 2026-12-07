function out = cycleChoiceProbe()
choices = ["true", "on", "1", "yes"];
names = cellstr(reshape(["one", "two"], 2, 1));
words = "";
for word = ["one", "two"]
    words = words + word;
end
total = 0;
for values = [1 2; 3 4]
    total = total + values(2);
end
out = struct("text", strcmpi("YES", choices), ...
    "cellText", strcmpi(reshape({'on', 'OFF'}, 2, 1), 'ON'), "exact", strcmp(choices, "ON"), ...
    "logical", [islogical(true), islogical(false(0, 2)), islogical(1)], ...
    "scalar", [isscalar(""), isscalar('ab'), isscalar([1, 2]), isscalar(true)], ...
    "nameShape", size(names), "names", {names}, "words", words, "columnTotal", total);
end
