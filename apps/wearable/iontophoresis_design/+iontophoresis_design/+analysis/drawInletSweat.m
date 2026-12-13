function drawInletSweat(axesById,inlet)
ax=axesById.inlet;
tag=ax.Tag;
cla(ax,"reset");
ax.Tag=tag;
if isempty(inlet)
    title(ax,"Solve, then position the inlet in Inspect");
    return
end
yyaxis(ax,"left");
rate=plot(ax,inlet.timeMin,inlet.rate,"LineWidth",1.4);
rate(1).LineStyle="--";
rate(2).LineStyle="-";
rate(2).Color=rate(1).Color;
yyaxis(ax,"right");
volume=plot(ax,inlet.timeMin,inlet.volume,"LineWidth",1.4);
volume(1).LineStyle="--";
volume(2).LineStyle="-";
volume(2).Color=volume(1).Color;
xlim(ax,inlet.timeMin([1 end]));
xlabel(ax,"Time from stimulation onset (min)");
title(ax,"Inlet sweat estimate");
legend(ax,[rate(1) rate(2) volume(1) volume(2)], ...
    ["Rate lower (µL/min)","Rate higher (µL/min)","Volume lower (µL)","Volume higher (µL)"], ...
    Location="northwest",NumColumns=2);
grid(ax,"on");
end
