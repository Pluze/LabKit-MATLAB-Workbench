function draw(axesById,model)
raw = axesById.raw;
processed = axesById.processed;
for ax = [raw,processed]
    legend(ax,"off");
    delete(findall(ax,"Type","line"));
    cla(ax);
    axis(ax,"on");
    axis(ax,"auto");
    hold(ax,"on");
    xlabel(ax,"Raman shift (cm⁻¹)");
    box(ax,"on");
end
if isempty(model.items)
    raman.workbench.emptyView(raw,processed,"Spectra",model.message);
    return
end
title(raw,"Raw intensity and dashed baseline");
ylabel(raw,"Intensity (source units)");
title(processed,model.mode);
ylabel(processed,"Intensity (source units)");
if model.mode=="Normalized"
    ylabel(processed,"Relative intensity");
elseif model.mode=="Stacked"
    ylabel(processed,"Scaled + offset");
end
items = model.items;
colors = lines(numel(items));
if numel(items)>7
    colors = turbo(numel(items)+2);
end
for i = 1:numel(items)
    t = items(i);
    color = colors(i,:);
    plot(raw,t.x,t.y,Color=color,DisplayName=t.name,LineWidth=1.2);
    plot(raw,t.x,t.baseline,"--",Color=color,HandleVisibility="off");
    y = t.smooth;
    if model.mode=="Normalized"
        y = t.normalized;
    elseif model.mode=="Stacked"
        y = (y-min(y))/max(rangeLocal(y),eps)+1.2*(i-1);
    end
    plot(processed,t.x,y,Color=color,DisplayName=t.name,LineWidth=1.4);
    if model.markers
        ids = t.peaks(:,1);
        plot(processed,t.x(ids),y(ids),"o",Color=color,MarkerSize=5,HandleVisibility="off");
    end
end
limits = ylim(processed);
ylim(processed,limits+[-1 1]*diff(limits)*0.04);
legend(raw,Location="best",Interpreter="none",Box="off",NumColumns=ceil(numel(items)/5));
hold(raw,"off");
hold(processed,"off");
end

function value = rangeLocal(y)
value = max(y)-min(y);
end
