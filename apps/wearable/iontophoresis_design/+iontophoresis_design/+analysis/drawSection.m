function drawSection(axesById,model)
iontophoresis_design.analysis.drawInletSweat(axesById,model.inlet);
cut = axesById.cut;
plan = axesById.plan;
cla(cut);
cla(plan);
r = model.result;
if isempty(r)
    title(cut,"Solve a layout to view the section");
    title(plan,"Electrode plane");
    colorbar(cut,"off");
    colorbar(plan,"off");
    return
end
a = model.points(1,:);
b = model.points(2,:);
lengthMM = norm(b-a);
distance = linspace(0,lengthMM,max(2,1+ceil(2*lengthMM/r.step)));
xy = a+distance(:)/lengthMM.*(b-a);
idx=1:numel(r.sliceDepth);
if model.isSweatField
    data=iontophoresis_design.analysis.inletSweatMap(r,model.inletDiameter,model.drugScenario,model.map,model.inlet);
    scenario=["Lower" "Higher"];
    heading=compose("%s estimate · %.4g mm inlet · %s scenario",model.map,model.inletDiameter,scenario(model.drugScenario));
    unit="µL";
    if model.map=="Peak sweat rate", unit="µL/min"; end
    if model.map=="Rate match to P"
        unit="%";
        heading=compose("Rate match to P · %.4g mm inlet · %s scenario",model.inletDiameter,scenario(model.drugScenario));
        if ~any(isfinite(data),"all")
            heading="Move P to a complete inlet with predicted sweat";
        else
            heading=heading+newline+"100% = identical flow over time · 0% = no shared flow";
        end
    elseif ~any(isfinite(data),"all")
        heading=heading+newline+"Inlet does not fit inside the domain";
    end
else
    [data,heading,unit]=iontophoresis_design.analysis.mapData(r,model.map,model.index,model.drugFrame,model.drugScenario);
end
volumeMap=model.map;
if volumeMap=="Field at 5 mm", volumeMap="Electric field"; end
surfaceOnly=model.isSweatField || ismember(model.map,["Contact current","Anodal charge","Anodal exposure"]);
qx=min(r.x(end),max(r.x(1),xy(:,1)));
qy=min(r.y(end),max(r.y(1),xy(:,2)));
if surfaceOnly
    if model.isSweatField
        values=iontophoresis_design.analysis.inletSection(r,xy, ...
            model.inletDiameter,model.drugScenario,model.map,model.inlet);
    else
        values=interp2(r.x,r.y,data,qx,qy);
    end
    scatter(cut,distance,values,12,values,"filled");
    cut.YDir="normal";
    ylabel(cut,unit);
    title(cut,model.map+" along A–B at the surface");
    if model.isSweatField, title(cut,model.map+" for inlet centers along A–B"); end
else
    edges=r.zEdges(idx(1):idx(end)+1);
    values=zeros(numel(idx),numel(distance));
    for k=1:numel(idx)
        plane=iontophoresis_design.analysis.mapData(r,volumeMap,idx(k),model.drugFrame,model.drugScenario);
        values(k,:)=interp2(r.x,r.y,plane,qx,qy)';
    end
    z=reshape([edges(1:end-1);edges(2:end)],[],1);
    [X,Z]=meshgrid(distance,z);
    surface(cut,X,Z,zeros(size(Z)),repelem(values,2,1),"EdgeColor","none","FaceColor","interp");
    cut.YDir="reverse";
    ylabel(cut,"Depth (mm)");
    title(cut,volumeMap+" along A–B");
    yline(cut,r.anatomy.glandBand,":",Color=[0.85 0.85 0.85], ...
        HitTest="off",PickableParts="none");
end
view(cut,2);
axis(cut,"auto");
cut.XLimitMethod="tight";
cut.YLimitMethod="tight";
xlabel(cut,"Distance from A (mm)");
limits=[min(data,[],"all") max(data,[],"all")];
if model.map=="Rate match to P"
    limits=[0 100];
elseif volumeMap=="Carbachol concentration"
    limits=[0 r.sweat.maxConcentration];
elseif ~surfaceOnly
    for k=1:numel(r.sliceDepth)
        plane=iontophoresis_design.analysis.mapData(r,volumeMap,k,model.drugFrame,model.drugScenario);
        limits=[min(limits(1),min(plane,[],"all")) max(limits(2),max(plane,[],"all"))];
    end
end
[limits,scale,palette]=globalColorMapping(limits,model.colorMapping,model.colorGamma);
mapImage=imagesc(plan,data);
if model.isSweatField, mapImage.AlphaData=isfinite(data); end
cut.ColorScale=scale;
plan.ColorScale=scale;
clim(cut,limits);
clim(plan,limits);
colormap(cut,palette);
colormap(plan,palette);
cb=colorbar(cut);
cb.Label.String=unit;
cbPlan=colorbar(plan);
cbPlan.Label.String=unit;
hold(plan,"on");
origin = [r.x(1) r.y(1)];

for k=1:numel(model.pads)
    v = model.pads(k).shape.Vertices;
    pix = (v-origin)/r.step+1;
    geom = polyshape(pix,Simplify=false);
    color = [0.85 0.35 0.12];
    if model.pads(k).role=="CATHODE"
        color = [0.08 0.45 0.75];
    end
    plot(plan,geom,"FaceColor","none","EdgeColor",color);
end
pts = (model.points-origin)/r.step+1;
plot(plan,pts(:,1),pts(:,2),"k-","LineWidth",1.4);
text(plan,pts(:,1),pts(:,2),[" A";" B"],"VerticalAlignment","bottom");
if isfield(model,"probe")
    probe=(model.probe-origin)/r.step+1;
    if isfield(model,"inletDiameter") && isfield(r,"sweat")
        angle=linspace(0,2*pi,129);
        radius=model.inletDiameter/(2*r.step);
        if isfinite(radius)
            plot(plan,probe(1)+radius*cos(angle),probe(2)+radius*sin(angle), ...
                "w--","LineWidth",1.5,"HitTest","off","PickableParts","none");
        end
    end
    text(plan,probe(1),probe(2)," P","FontWeight","bold","VerticalAlignment","top");
end
hold(plan,"off");
axis(plan,"equal");
plan.YDir = "normal";
% Point editor works in grid coordinates. Axis labels retain DXF millimetres.
xticks(plan,linspace(1,numel(r.x),5));
yticks(plan,linspace(1,numel(r.y),3));
xticklabels(plan,compose("%.4g",origin(1)+(xticks(plan)-1)*r.step));
yticklabels(plan,compose("%.4g",origin(2)+(yticks(plan)-1)*r.step));
xlabel(plan,"x (mm)");
ylabel(plan,"y (mm)");
title(plan,heading);
fitPlanBox(plan,[0.5 numel(r.x)+0.5],[0.5 numel(r.y)+0.5]);
end

function fitPlanBox(ax,x,y)
% Fit the unpadded view each time. Reusing padded limits compounds whitespace
% while MATLAB lays out the rulers and color bar or resizes the window.
key="IontophoresisPlanBox";
if ~isappdata(ax,key)
    addlistener(ax,"MarkedClean",@(~,~) resizePlan(ax,key));
end
setappdata(ax,key,struct("view",[x;y],"last",[]));
resizePlan(ax,key);
end

function resizePlan(ax,key)
if isempty(findobj(ax,Type="image")) || ax.DataAspectRatioMode~="manual"
    return
end
sizeXY=ax.InnerPosition(3:4);
if any(sizeXY<=0)
    return
end
state=getappdata(ax,key);
current=[ax.XLim;ax.YLim];
if ~isempty(state.last) && ~isequal(state.last,current)
    % A zoom or pan supplies a new view in grid coordinates.
    state.view=current;
end
span=diff(state.view,1,2);
scale=max(span./sizeXY(:));
bounds=mean(state.view,2)+scale*sizeXY(:)*[-.5 .5];
if max(abs(bounds-current)./scale,[],"all")<.5
    state.last=current;
    setappdata(ax,key,state);
    return
end
state.last=bounds;
setappdata(ax,key,state);
set(ax,"XLim",bounds(1,:),"YLim",bounds(2,:));
end

function [limits,scale,palette]=globalColorMapping(limits,mapping,gamma)
scale="linear";
sample=linspace(0,1,1024)';
base=parula(numel(sample));
palette=base;
if any(~isfinite(limits))
    limits=[0 1];
    return
end
if limits(1)==limits(2)
    % MATLAB requires increasing limits even for a constant solution.
    delta=max(abs(limits(1))*0.01,eps);
    limits=limits+[-delta delta];
    return
end
switch mapping
    case "Gamma"
        palette=interp1(sample,base,sample.^gamma);
    case "Log"
        if limits(1)>0
            scale="log";
        else
            % Signed log keeps both signs and zero on the global data scale.
            % The linear transition near zero is 1% of the largest magnitude.
            data=linspace(limits(1),limits(2),numel(sample))';
            transition=0.01*max(abs(limits));
            mapped=sign(data).*log1p(abs(data)/transition);
            normalized=(mapped-mapped(1))/(mapped(end)-mapped(1));
            palette=interp1(sample,base,normalized);
        end
end
end
