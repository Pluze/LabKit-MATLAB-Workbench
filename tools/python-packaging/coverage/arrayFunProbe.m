function out = arrayFunProbe()
offset = 2;
values = struct("offset", offset);
callback = @(x) x + values.offset;
values.offset = 100;
a = arrayfun(callback, [1 2; 3 4]);
b = arrayfun(@(x, y) x > y, reshape([1, 5], 2, 1), reshape([2, 3], 2, 1));
c = arrayfun(@(x) [x, -x], [1 2; 3 4], "UniformOutput", false);
d = arrayfun(@(x) x, reshape([], 0, 2), UniformOutput=false);
records = [struct("value", 3), struct("value", 8)];
e = arrayfun(@(row) row.value, records);
out = struct("numeric", a, "logical", b, "cellShape", size(c), ...
    "cells", {c}, "emptyShape", size(d), "records", e, "currentOffset", values.offset);
end
