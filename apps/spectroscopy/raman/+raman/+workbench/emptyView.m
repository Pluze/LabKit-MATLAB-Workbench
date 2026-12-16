function emptyView(top,bottom,heading,detail)
% Avoid showing numerical axes before a result exists.
for ax = [top bottom]
    hold(ax,"off");
    title(ax,"");
    axis(ax,"off");
end
text(top,0.5,0.20,heading,"Units","normalized","HorizontalAlignment","center", ...
    "FontSize",16,"FontWeight","bold","Color",[0.09 0.17 0.25]);
text(top,0.5,0.06,detail,"Units","normalized","HorizontalAlignment","center", ...
    "FontSize",11,"Color",[0.31 0.38 0.47]);
end
