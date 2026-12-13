function draw(axesById,model)
ax = axesById.main;
cla(ax);
r = model.result;
if isempty(r)
    colorbar(ax,"off");
    heading = "Electrode footprints";
else
    [data,heading,unit] = iontophoresis_design.analysis.mapData(r,model.map,model.index);
    imagesc(ax,r.x,r.y,data);
    if model.map=="Electric field"
        clim(ax,"auto");
    elseif model.map=="Potential" && r.voltage>0
        clim(ax,[0 r.voltage]);
    else
        clim(ax,"auto");
    end
    cb = colorbar(ax);
    cb.Label.String = unit;
end
ax.YDir = "normal";
hold(ax,"on");
for k=1:numel(model.pads)
    positive = model.pads(k).role=="ANODE";
    color = [0.88 0.33 0.1];
    if model.pads(k).role=="CATHODE"
        color = [0.05 0.45 0.75];
    elseif ~positive
        color = [0.45 0.45 0.45];
    end
    for j=1:numboundaries(model.pads(k).shape)
        [x,y] = boundary(model.pads(k).shape,j);
        plot(ax,x,y,"Color",color,"LineWidth",1.2+1.8*(k==model.selected));
    end
    [cx,cy] = centroid(model.pads(k).shape);
    if ~isinterior(model.pads(k).shape,cx,cy)
        triangles = triangulation(model.pads(k).shape);
        [centres,radii] = incenter(triangles);
        [~,largest] = max(radii);
        cx = centres(largest,1);
        cy = centres(largest,2);
    end
    label = string(k);
    if model.pads(k).role=="CATHODE"
        label = compose("−%d",k);
    end
    if positive
        label = compose("+%d",k);
    end
    text(ax,cx,cy,label,"HorizontalAlignment","center","BackgroundColor","white","Color","black");
end
hold(ax,"off");
axis(ax,"equal");
axis(ax,"tight");
xlabel(ax,"x (mm)");
ylabel(ax,"y (mm)");
title(ax,heading);
end
