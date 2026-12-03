function result = charCaseProbe(value)
chars = char(value);
chars(1) = upper(chars(1));
result = struct("title", string(chars), "size", size(chars), ...
    "substring", chars([3, 1]), "lower", lower(["ONE","TWO"]));
chars([2, 3]) = 'x';
result.broadcast = chars;
chars(2) = [];
result.deleted = chars;
chars(end+1) = '!';
result.appended = chars;
end
