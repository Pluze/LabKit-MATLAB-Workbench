function view = present(applicationState)
s = applicationState.session;
r = s.result;
summary = "Open a DXF in 1 Select.";
status = "Add an anode and a cathode to begin.";
rows = cell(0,8);
ready = false;
padChoices = "1";
role = "Unassigned";
active = [];
if ~isempty(s.library)
    summary = s.importSummary;
end
if ~isempty(s.pads)
    roles = string({s.pads.role})';
    summary = compose("Board · %d anodes · %d cathodes · %d unassigned", ...
        nnz(roles=="ANODE"),nnz(roles=="CATHODE"),nnz(roles=="Unassigned"));
    padChoices = string(1:numel(roles));
    role = roles(str2double(s.pad));
    ready = ~any(roles=="Unassigned") && any(roles=="ANODE") && any(roles=="CATHODE");
    active = find(roles~="Ignore");
    status = "Assign each electrode in 2 Arrange. Include at least one anode and one cathode.";
    if ready
        status = "Ready. Check the drive settings, then run the 3D solve.";
    end
    if ~isequal(s.applied,applicationState.project)
        r = [];
    end
    if ~isempty(r)
        status = compose("%s · %.3f mm · %.3g mA · %.3g mA/cm² mean anode · %g s · %.3g V · R = %.4g Ω", ...
            r.target,r.zEdges(end),r.totalMA,r.meanDensity,r.duration,r.voltage,r.resistanceOhm);
        outcome="Target reached";
        if r.limited, outcome="Voltage limited"; end
        status=compose("%s · Requested %.4g mA · Delivered %.4g mA · Required %.4g V", ...
            outcome,r.requestedMA,r.totalMA,r.requiredVoltage)+newline+status;
        if isfield(r,"sweat")
            passive=sort(1000*r.sweat.passiveDoseMG(end,:));
            entered=sort(1000*r.sweat.deliveredMG);
            status=status+newline+compose("Anode gel %.4g µL · Loaded %.4g mg · Entered %.3g–%.3g µg (includes %.3g–%.3g µg passive)", ...
                r.sweat.gelVolumeUL,r.sweat.loadedMG,entered(1),entered(2),passive(1),passive(2));
        end
        if isfield(r,"subgridHoles") && r.subgridHoles>0
            status=status+newline+compose("%d holes are smaller than the contact grid. Refine to resolve their electrical effect.",r.subgridHoles);
        end
        g = r.geometry;
        rows = [num2cell(active(:)),cellstr(roles(active)), ...
            num2cell([r.padMA,r.padMA./(g.area/100),g.width,g.height,g.area,g.gap])];
    end
end
if s.solveError ~= "" && isequal(s.failedProject,applicationState.project)
    status = s.solveError;
elseif ~isempty(r)
    status = status + newline + "Open 4 Inspect for the section and plan view.";
end
slices = "Run solve";
regionText = "Run a solve to see the anatomical depth guide.";
drugTimes = "Pulse end";
drugFrame = 1;
hasSweat = ~isempty(r) && isfield(r,"sweat");
if ~isempty(r)
    slices = r.anatomy.labels;
    band=r.anatomy.glandBand;
    regionText=compose("Eccrine sampling band %.1f–%.1f mm (reference). Ducts extend toward the surface. Electrical tissue is uniform.",band(1),band(2));
end
if hasSweat
    drugTimes=compose("%.4g min",r.sweat.frameMin);
    defaultFrame=numel(drugTimes);
    if r.totalMA>0 && r.duration>0
        [~,defaultFrame]=min(abs(r.sweat.frameMin-r.duration/60));
        drugTimes(defaultFrame)="Pulse end · "+drugTimes(defaultFrame);
    end
    drugFrame=find(drugTimes==s.drugTime,1);
    if isempty(drugFrame), drugFrame=defaultFrame; end
end
index = find(slices == s.slice,1);
if isempty(index)
    index = 1;
end
if ~isempty(r)
    regionText = slices(index)+newline+regionText;
end
model = struct("index",index,"pads",{s.pads},"result",r,"map",s.map,"selected",str2double(s.pad));
model.drugFrame=drugFrame;
model.drugScenario=1+double(s.drugCase=="Higher");
model.isSweatField=ismember(s.map,["Collected sweat volume","Peak sweat rate","Rate match to P"]);
if hasSweat && model.isSweatField
    regionText="Compare both scenarios and check volume. Two weak inlets can match. The model may underestimate sweat beyond the anode.";
end
if strlength(s.importSummary)>0 && ~isempty(s.pads)
    summary=s.importSummary+newline+summary;
end
nextStep = "To draw electrodes instead, open 2 Arrange.";
if ~isempty(r)
    nextStep = "Solution ready. Open 4 Inspect to view the section.";
elseif ready
    nextStep = "Both terminals are assigned. Continue to 3 Solve.";
elseif ~isempty(s.pads)
    nextStep = "Add electrodes in 1 Select or assign their terminals in 2 Arrange.";
elseif ~isempty(s.library)
    nextStep = "Click a region, then add it as an anode or cathode.";
end
estimate="Add electrodes to estimate solve time and memory.";
if ~isempty(active)
    try
        plan=iontophoresis_design.analysis.meshPlan(s.pads(active),applicationState.project);
        estimate=plan.description;
    catch ME
        estimate=string(ME.message);
        ready=false;
    end
end
clipLabel="Clip electrode to selected opening";
if isscalar(s.selectedPads), clipLabel="Clip "+s.pad+" to selected opening"; end
padValue="None";
if ~isempty(s.selectedPads), padValue=s.pad; end
view = labkit.app.view.Snapshot().value("map",s.map).text("meshEstimate",estimate).text("nextStep",nextStep).text("importDesign","").text("board",compose("%d electrodes",numel(s.pads))) ...
    .text("simulation","").text("sections","").text("summary",summary).text("status",status) ...
    .choices("slice",slices).value("slice",slices(index)) ...
    .text("sliceRegion",regionText) ...
    .choices("drugTime",drugTimes).value("drugTime",drugTimes(drugFrame)) ...
    .enabled("drugTime",hasSweat && s.map=="Carbachol concentration") ...
    .enabled("drugCase",hasSweat && (s.map=="Carbachol concentration" || model.isSweatField)) ...
    .enabled("slice",~isempty(r) && ismember(s.map,["Electric field","Potential","Tissue current density","Carbachol concentration"])) ...
    .enabled("current",applicationState.project.drive=="Total current") ...
    .enabled("density",applicationState.project.drive=="Mean anode density") ...
    .choices("pad",["None" padChoices]).value("pad",padValue).value("role",role) ...
    .enabled("role",~isempty(s.selectedPads)).enabled("pad",~isempty(s.pads)) ...
    .enabled("solve",ready).tableData("currents",rows,Columns=["Pad","Role","Branch (mA)","mA/cm²","W (mm)","H (mm)","Area (mm²)","Gap (mm)"]);
if ~isempty(s.pads)
    anode=string({s.pads.role})=="ANODE";
    areaCM2=sum(arrayfun(@(pad) area(pad.shape),s.pads(anode)))/100;
    if areaCM2>0
        if applicationState.project.drive=="Total current"
            derived=applicationState.project.current/areaCM2;
            field="density";
        else
            derived=applicationState.project.density*areaCM2;
            field="current";
        end
        if isfinite(derived)
            view=view.value(field,derived);
        end
    end
end
groups="Connected regions";
if ~isempty(s.catalog)
    groups=[groups unique(iontophoresis_design.workbench.sourceGroups(s.catalog),"stable")];
end
view=view.choices("sourceGroup",groups).value("sourceGroup",s.sourceGroup) ...
    .enabled("sourceGroup",~isempty(s.catalog)).enabled("placeCathode",~isempty(s.library));
sf=iontophoresis_design.workbench.boardFrame(s.library);
sourceHit=struct("points",[NaN NaN],"selectedIndex",1,"locked",true,"backgroundClickOnly",true);
view=view.pointSlots("sourceHit",sourceHit,ImageSize=sf.size,Enabled=~isempty(s.library));
sourceChoices = string(1:max(1,numel(s.library)));
hasPads = ~isempty(s.pads);
centre = [0 0];
if hasPads
    [centre(1),centre(2)] = centroid(s.pads(str2double(s.pad)).shape);
end
measure=s.boardTool=="Measure";
board = struct("measure",measure,"rulerMM",s.rulerMM,"frame",s.boardFrame,"library",{s.library},"pads",{s.pads},"pad",s.pad,"sourceIndex",s.sourceIndex);
view = view.renderPlot("boardPlot",board,ViewRevision=string(s.revision)+s.boardTool) ...
    .renderPlot("sourcePlot",board,ViewRevision=string(s.revision)) ...
    .choices("sourceIndex",sourceChoices).value("sourceIndex",s.sourceIndex) ...
    .enabled("sourceIndex",~isempty(s.library)).enabled("placeOne",~isempty(s.library)) ...
    .enabled("clipContact",~isempty(s.library) && isscalar(s.selectedPads)) ...
    .text("clipContact",clipLabel) ...
    .enabled("placeAll",~isempty(s.library)).value("centreX",centre(1)).value("centreY",centre(2)) ...
    .enabled("width",s.primitive=="Rectangle").enabled("height",s.primitive=="Rectangle") ...
    .enabled("radius",s.primitive=="Circle");
frame=s.boardFrame;
drawMode=s.boardTool=="Draw";
markers=struct("points",frame.points,"selectedIndex",str2double(s.pad), ...
    "selectedIndices",s.selectedPads,"locked",false,"backgroundClickOnly",drawMode);
for j=1:numel(s.pads)
    shape=s.pads(j).shape;
    [x,y]=boundary(shape);
    vertices=[x(:) y(:)];
    [cx,cy]=centroid(shape);
    labelXY=[cx cy];
    if ~isinterior(shape,cx,cy)
        [centres,radii]=incenter(triangulation(shape));
        [~,largest]=max(radii);
        labelXY=centres(largest,:);
    end
    color=[0.42 0.45 0.49]; label=string(j);
    if s.pads(j).role=="ANODE"
        color=[0.85 0.30 0.08]; label="+"+label;
    elseif s.pads(j).role=="CATHODE"
        color=[0.04 0.39 0.71]; label="-"+label;
    end
    markers.outlines(j)=struct("vertices",(vertices-[cx cy])/frame.unit, ...
        "color",color,"label",label,"labelOffset",(labelXY-[cx cy])/frame.unit);
end
if drawMode
    markers.drawShape=lower(s.primitive);
elseif measure
    markers.drawShape="line";
    markers.distanceScale=frame.unit;
    markers.distanceUnit="mm";
end
view=view.pointSlots("boardMarkers",markers,ImageSize=frame.size,Enabled=hasPads || drawMode || measure);
canSubtract=numel(s.selectedPads)==2;
subtractLabel="Subtract electrodes";
if canSubtract
    subtractLabel=compose("Subtract %d from %d",s.selectedPads(2),s.selectedPads(1));
end
view=view.enabled("subtractPads",canSubtract).enabled("swapSubtractOrder",canSubtract) ...
    .text("subtractPads",subtractLabel).enabled("clearBoard",hasPads).enabled("exportDxf",hasPads).enabled("centerBoard",hasPads);
for id=["centreX","centreY","duplicate","deletePad","centerSelected","rotation","rotateSelected"]
    view=view.enabled(id,~isempty(s.selectedPads));
end
for action=["Undo","Redo"]
    id=lower(action)+"Board";
    history=s.(id);
    label=action;
    if ~isempty(history)
        label=action+" "+history{end}.edit;
    end
    view=view.enabled(id,~isempty(history)).text(id,label);
end
model.pads = model.pads(active);
model.points = s.points;
model.probe=s.probe;
model.inletDiameter=s.inletDiameter;
model.colorMapping=s.colorMapping;
model.colorGamma=s.colorGamma;
view=view.enabled("colorGamma",s.colorMapping=="Gamma");
view = view.enabled("alignX",~isempty(r)).enabled("alignY",~isempty(r));
points = nan(3,2);
reading="Run a solve to sample the map.";
dims = [];
if ~isempty(r)
    xy=s.probe;
    reading=compose("P (%.2f, %.2f) mm",xy(1),xy(2));
    if ~model.isSweatField
        [field,~,unit]=iontophoresis_design.analysis.mapData(r,s.map,index,model.drugFrame,model.drugScenario);
        fieldValue=interp2(r.x,r.y,field,xy(1),xy(2));
        reading=reading+compose(" · %s: %.4g %s",s.map,fieldValue,unit);
    end
    points = 1+([s.points;xy]-[r.x(1) r.y(1)])/r.step;
    dims = [numel(r.y) numel(r.x)];
end
slots = struct("points",points,"selectedIndex",1,"locked",false);
view = view.pointSlots("anchors",slots,ImageSize=dims,Enabled=~isempty(r));
inlet=[];
if ~isempty(r) && isfield(r,"sweat")
    inlet=iontophoresis_design.analysis.inletSweat(r,s.probe,model.inletDiameter);
    if isempty(inlet)
        reading=reading+newline+"Move or resize the inlet to fit inside the solved skin.";
    else
        poreCount=inlet.areaMM2*r.sweat.anatomicalPoresPerCM2/100;
        opening=compose("Opening %.3g mm² · ~%.3g sweat pores",inlet.areaMM2,poreCount);
        relativePeak=compose("Peak flow ≈ %.3g / %.3g × reference per gland", ...
            inlet.peakGlandEquivalents(1),inlet.peakGlandEquivalents(2));
        reading=opening+newline+relativePeak+newline+reading;
        window=compose("%.4g–%.4g min",inlet.timeMin(1),inlet.timeMin(end));
        if all(inlet.peak==0)
            reading="0 µL from "+window+". No sweat predicted at this inlet."+newline+reading;
        else
            [low,from,span]=iontophoresis_design.analysis.lowestInletRate(inlet);
            if inlet.timeMin(end)-inlet.timeMin(1)<=span
                summary=compose("Full mean %.3g / %.3g µL/min",low(1),low(2));
            else
                summary=compose("Lowest %g-min mean (µL/min)",span)+newline+ ...
                    compose("Lower %.3g · %.2f–%.2f min",low(1),from(1),from(1)+span)+newline+ ...
                    compose("Higher %.3g · %.2f–%.2f min",low(2),from(2),from(2)+span);
            end
            reading=summary+newline+reading;
            reading=compose("%.3g–%.3g µL",inlet.volume(end,1),inlet.volume(end,2))+ ...
                " · "+window+" · ideal capture"+newline+ ...
                compose("Peak %.3g–%.3g µL/min · at %.2f / %.2f min", ...
                inlet.peak(1),inlet.peak(2),inlet.peakTime(1),inlet.peakTime(2))+newline+reading;
        end
        if r.gelAfterPulse=="Keep on skin" || inlet.timeMin(1)<r.duration/60
            gap=iontophoresis_design.analysis.inletContactClearance(model.pads,xy,model.inletDiameter/2);
            if gap<0
                reading="Inlet overlaps a contact while worn. Check access."+newline+reading;
            elseif gap==0
                reading="Contact clearance 0 mm (touching)"+newline+reading;
            else
                reading=compose("Contact clearance %.4g mm",gap)+newline+reading;
            end
        end
    end
end
model.inlet=inlet;
view=view.text("probeReading",reading).renderPlot("cutView",model, ...
    ViewRevision=string(s.revision)+"-"+s.map+"-"+s.slice);
history = s.gridHistory;
if isempty(s.applied) || ~isequal(rmfield(s.applied,"stepMM"),rmfield(applicationState.project,"stepMM"))
    history = [];
end
study = cell(numel(history),8);
for j=1:numel(history)
    row = history(j);
    study(j,1:5)={compose("%d × %d",row.nx,row.ny),row.step,row.gapCells,row.cells,row.R};
    study{j,8}=compose("%.4g × %.4g",row.nx*row.step,row.ny*row.step);
    if j>1
        previous=history(j-1);
        study{j,6}=100*(row.R/previous.R-1);
        study{j,7}=max(abs(row.padMA-previous.padMA));
    end
end
view=view.tableData("gridRuns",study,Columns=["XY cells","h (mm)","Min gap / h","3D cells", ...
    "Target R (Ω)","ΔR (%)","Max |Δ branch| (mA)","Domain XY (mm)"]);
end
