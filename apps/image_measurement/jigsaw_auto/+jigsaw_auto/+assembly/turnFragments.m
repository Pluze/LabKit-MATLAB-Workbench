function result = turnFragments(result,turns)
% Keep the click targets and geometric transforms in the displayed frame.
for k=1:turns
    result.image = rot90(result.image);
    result.labels = rot90(result.labels);
    if isfield(result,'sheetSize')
        result.sheetSize = size(result.labels);
    end
    offset = 1i*(size(result.image,1)+1);
    result.centers = -1i*result.centers+offset;
    result.rotation = -1i*result.rotation;
    result.shift = -1i*result.shift+offset;
end
result.turns = mod(result.turns+turns,4);
end
