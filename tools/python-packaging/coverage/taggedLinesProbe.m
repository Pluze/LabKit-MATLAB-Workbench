function out = taggedLinesProbe(ax)
kept = plot(ax, [4 5], [1 2], 'LineWidth', 1.7, 'Tag', 'base');
hold(ax, 'on');
trim1 = plot(ax, [1 2], [3 4], 'Color', [1 0 0], 'LineWidth', 1.0, 'Tag', 'trim');
plot(ax, [2 3], [5 6], 'Color', [0 0 1], 'LineWidth', 1.2, 'Tag', 'trim');
matches = findobj(ax, 'Tag', 'trim');
lastX = matches(1).XData;
count = numel(findobj(ax, 'Type', 'line'));
delete(matches);
remaining = numel(findobj(ax, 'Type', 'line'));
delete(findobj(ax, 'Tag', 'absent'));
out = struct("lastX", lastX, "allLines", count, "remaining", remaining, ...
    "deletedValid", isgraphics(trim1), "keptValid", isgraphics(kept));
end
