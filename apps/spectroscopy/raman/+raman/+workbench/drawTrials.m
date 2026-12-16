function drawTrials(axesById,model)
signal = axesById.signal;
effect = axesById.effect;
for ax = [signal effect]
    legend(ax,"off");
    delete(findall(ax,"Type","line"));
    cla(ax);
    axis(ax,"on");
    axis(ax,"auto");
    box(ax,"on");
    xlabel(ax,"Raman shift (cm⁻¹)");
    ylabel(ax,"");
    title(ax,"");
    hold(ax,"on");
end
p = model.preview;
if isempty(p) || isempty(p.items)
    raman.workbench.emptyView(signal,effect,"Parameter Playground", ...
        "Compare two trial settings with the current run.");
    return
end
colors = [0.14 0.23 0.35;0.00 0.52 0.47;0.83 0.33 0.08];
labels = ["Run","A","B"]+" = "+compose("%.8g",p.values(:)).';
styles = ["-","--",":"];
items = p.items;
x = items(1).x;
detection = ismember(p.key,["noiseFactor","minWidth"]);
band = ismember(p.key,["low","high"]);
title(signal,"Corrected spectra and band measurements");
ylabel(signal,"Intensity");
if detection
    title(signal,"Candidate peaks on the same processed spectrum");
    title(effect,"Accepted peak positions by setting");
    ylabel(effect,"Setting");
    yticks(effect,1:3);
    yticklabels(effect,labels);
    ylim(effect,[0.5 3.5]);
    xlim(effect,x([1 end]));
else
    set(effect,"YTickMode","auto","YTickLabelMode","auto");
    title(effect,"Change from the current run");
    ylabel(effect,"Δ intensity");
end
if band
    title(signal,"Band maximum and integrated area");
    title(effect,"Integration intervals on the corrected trace");
    ylabel(effect,"Intensity");
    plot(effect,x,items(1).smooth,Color=[0.76 0.78 0.82],HandleVisibility="off");
end
for k = 1:3
    t = items(k);
    label = labels(k)+sprintf("  |  %.3f cm⁻¹   H %.4g   %d peaks",t.band(1),t.band(2),size(t.peaks,1));
    if band
        label = labels(k)+sprintf("  |  %.3f cm⁻¹   H %.4g   Area %.4g",t.band);
    end
    plot(signal,x,t.smooth,styles(k),Color=colors(k,:),DisplayName=label,LineWidth=1.7);
    if detection
        ids = t.peaks(:,1);
        plot(signal,x(ids),t.smooth(ids),"o",MarkerSize=12-2*k,Color=colors(k,:),HandleVisibility="off");
        plot(effect,x(ids),k*ones(size(ids)),"o",Color=colors(k,:),MarkerFaceColor=colors(k,:));
    elseif band
        if p.key=="low"
            bounds = [p.values(k) model.high];
        else
            bounds = [model.low p.values(k)];
        end
        inside = x>=bounds(1) & x<=bounds(2);
        plot(effect,x(inside),t.smooth(inside),styles(k),Color=colors(k,:),LineWidth=8-2*k);
        plot(effect,t.band(1),t.band(2),"o",Color=colors(k,:),MarkerSize=13-2*k);
    elseif k>1
        plot(effect,x,t.smooth-items(1).smooth,styles(k),Color=colors(k,:),LineWidth=1.6);
    end
end
if band
    limits = [min([model.low p.values]) max([model.high p.values])];
    xlim(effect,limits+[-1 1]*diff(limits)*0.08);
end
% Include every trial even when a fixed viewport preceded a larger signal.
amplitudes = [items.smooth];
limits = [min(amplitudes(:)) max(amplitudes(:))];
if limits(2)>limits(1)
    ylim(signal,limits+[-1 1]*diff(limits)*0.08);
end
legend(signal,Location="northoutside",Interpreter="none",Box="off");
hold(signal,"off");
hold(effect,"off");
end
