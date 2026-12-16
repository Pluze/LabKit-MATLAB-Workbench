function [sourcePlot,layoutPlot,sourceControls,boardControls]=board()
sourcePlot=labkit.app.layout.plotArea("sourcePlot",@drawSource, ...
    Interactions={labkit.app.interaction.pointSlots("sourceHit",@pickChanged, ...
    Instruction="Click inside a region to select it.",OnBackgroundPressed=@pickAt)});
layoutPlot=labkit.app.layout.plotArea("boardPlot",@drawBoard,AxisIds="layout", ...
    Interactions={labkit.app.interaction.pointSlots("boardMarkers",@dragPads,Axis="layout", ...
        Instruction="Move an electrode, draw a shape, or drag between two points to measure.", ...
        OnSelectionChanged=@selectPad,OnBackgroundPressed=@placeAt)});
importRow=row("importRow",{labkit.app.layout.button("openDxf","Open DXF…",@openDxf,BusyMessage="Reading DXF regions…"), ...
    labkit.app.layout.field("sourceGroup",Kind="choice",Label="Layer / level", ...
        Choices="Connected regions",OnValueChanged=@selectGroup), ...
    choice("sourceIndex","Region","1","session.sourceIndex")});
terminals=row("terminals",{labkit.app.layout.group("polarityActions",{ ...
    button("placeOne","Add anode (+)",@placeOne), ...
    button("placeCathode","Add cathode (-)",@placeCathode)},Layout="horizontal"), ...
    button("placeAll","Add group without assigning polarity",@placeAll)});
sourceControls={importRow,labkit.app.layout.statusPanel("regionHelp",Presentation="note",Lines=3,Text="Select the opening that touches skin. Add it directly, or clip the selected board electrode to this opening at its DXF coordinates."),terminals,button("clipContact","Clip electrode to selected opening",@clipContact)};
shapeRow=row("shapeRow",{choice("primitive","Shape",["Rectangle","Circle"],"session.primitive"), ...
    number("width","Width (mm)",6),number("height","Height (mm)",4),number("radius","Radius (mm)",3), ...
    button("createPad","Add shape",@createPad)});
editRow=row("editRow",{labkit.app.layout.field("pad",Label="Electrode",Kind="choice",Choices="None",OnValueChanged=@choosePad), ...
    labkit.app.layout.field("role",Kind="choice",Label="Terminal", ...
    Choices=["Unassigned","ANODE","CATHODE","Ignore"],OnValueChanged=@assignRole), ...
    labkit.app.layout.field("centreX",Kind="numeric",Label="X (mm)",Value=0,OnValueChanged=@moveX), ...
    labkit.app.layout.field("centreY",Kind="numeric",Label="Y (mm)",Value=0,OnValueChanged=@moveY)});
actions=row("boardActions",{button("duplicate","Duplicate electrode",@duplicate),button("deletePad","Delete electrode",@deletePad)});

tool=choice("boardTool","Board tool",["Move","Draw","Measure"],"session.boardTool");
drawTools=labkit.app.layout.section("drawShapes","New electrode",{shapeRow, ...
    labkit.app.layout.statusPanel("shapeHelp",Presentation="note",Lines=2, ...
    Text="Drag to draw in Draw mode, or enter dimensions and click Add shape.")});
selected=labkit.app.layout.section("selectedPad","Selected electrode",{editRow,labkit.app.layout.group("rotateTools",{ ...
    labkit.app.layout.field("rotation",Kind="numeric",Label="Rotate by (°)",Value=0,Limits=[-360 360],Bind="session.rotation"), ...
    button("rotateSelected","Rotate selected",@rotateSelected)}),actions});
history=labkit.app.layout.group("historyActions",{button("undoBoard","Undo",@undoBoard), ...
    button("redoBoard","Redo",@redoBoard)},Layout="horizontal");
boardControls={labkit.app.layout.group("editTools",{tool,history, ...
    labkit.app.layout.group("centering",{button("centerBoard","Center design",@centerBoard),button("centerSelected","Center selected",@centerSelected)},Layout="horizontal"), ...
    row("subtractActions",{button("subtractPads","Subtract electrodes",@subtractPads), ...
        button("swapSubtractOrder","Swap order",@swapSubtractOrder)}), ...
    button("clearBoard","Clear board",@clearBoard)}), ...
    selected,drawTools,button("exportDxf","Export board as DXF",@exportDxf)};
end

function n=number(id,label,value)
n=labkit.app.layout.field(id,Kind="numeric",Label=label,Value=value,Bind="session."+id);
end
function n=choice(id,label,choices,bind)
n=labkit.app.layout.field(id,Kind="choice",Label=label,Choices=choices,Bind=bind);
end
function n=button(id,label,callback)
n=labkit.app.layout.button(id,label,callback);
end
function n=row(id,controls)
n=labkit.app.layout.group(id,controls,Layout="auto");
end

function drawBoard(ax,m)
frame=m.frame;
delete(findall(ax.layout,"Tag","boardRuler"));
axis(ax.layout,"equal");
xlabel(ax.layout,"x (mm)");
ylabel(ax.layout,"y (mm)");
title(ax.layout,"Electrode layout");
if m.measure && ~isempty(m.rulerMM)
    pts=(m.rulerMM-frame.origin)/frame.unit+1;
    line(ax.layout,pts(:,1),pts(:,2),"Color",[.12 .28 .45],"Marker","+","LineWidth",1.5,"Tag","boardRuler");
    text(ax.layout,mean(pts(:,1)),mean(pts(:,2)),compose("%.4g mm",norm(diff(m.rulerMM))), ...
        "VerticalAlignment","bottom","BackgroundColor","white","Tag","boardRuler");
end
xlim(ax.layout,[1 frame.size(2)]);
ylim(ax.layout,[1 frame.size(1)]);
ticks=linspace(1,frame.size(2),4);
xticks(ax.layout,ticks);
xticklabels(ax.layout,compose("%.4g",frame.origin(1)+(ticks-1)*frame.unit));
ticks=linspace(1,frame.size(1),4);
yticks(ax.layout,ticks);
yticklabels(ax.layout,compose("%.4g",frame.origin(2)+(ticks-1)*frame.unit));
end

function state=openDxf(state,ctx)
choice=ctx.chooseInputFile(["*.dxf;*.DXF","Planar DXF"],"");
if choice.Cancelled
    return
end
try
    started=tic;
    nextPrompt=10;
    if isMATLABReleaseOlderThan("R2023a")
        % Keep polygon operations on the client on the R2022b baseline.
        [library,summary,catalog]=iontophoresis_design.sourceFiles.readLayout(choice.Value,@checkImport);
    else
        job=parfeval(backgroundPool,@iontophoresis_design.sourceFiles.readLayout,3,choice.Value);
        cleanup=onCleanup(@() cancel(job));
        while ~strcmp(job.State,"finished")
            pause(0.1);
            if ~strcmp(job.State,"finished")
                checkImport();
            end
        end
        [library,summary,catalog]=fetchOutputs(job);
    end
catch ME
    if strcmp(ME.identifier,"iontophoresis_design:ImportCancelled")
        return
    end
    ctx.log("error","design.import.failed","DXF import failed.",Exception=ME);
    ctx.alert(ME.message,"DXF import failed");
    return
end
state.session.connected=library;
state.session.catalog=catalog;
state.session.sourceGroup="Connected regions";
state.session.library=library;
state.session.sourceIndex="1";
state.session.importSummary=summary;
state.session.revision=state.session.revision+1;

    function checkImport()
        if toc(started)<nextPrompt
            return
        end
        reply=ctx.chooseOption(compose("DXF import has taken %.0f seconds. Continue reading?",toc(started)), ...
            ["Keep waiting","Stop import"],Title="DXF import",DefaultChoice="Keep waiting",CancelChoice="Stop import");
        if reply.Cancelled || reply.Value=="Stop import"
            error("iontophoresis_design:ImportCancelled","Import cancelled.");
        end
        nextPrompt=toc(started)+10;
    end
end

function state=clipContact(state,ctx)
i=state.session.selectedPads;
opening=state.session.library(str2double(state.session.sourceIndex)).shape;
contact=intersect(state.session.pads(i).shape,opening);
if area(contact)==0
    ctx.alert("The selected opening and board electrode do not overlap in DXF coordinates.","Skin contact");
    return
end
state=remember(state,"skin contact");
state.session.pads(i).shape=contact;
state.session.pads(i).radius=0;
state=invalidate(state);
end

function state=placeOne(state,~)
state=addSelected(state,"ANODE");
end
function state=placeAll(state,~)
items=state.session.library;
pads=struct("role",repmat({"Unassigned"},size(items)),"shape",{items.shape});
state=append(state,pads,0,"group import");
end
function state=placeCathode(state,~)
state=addSelected(state,"CATHODE");
end

function state=addSelected(state,role)
item=state.session.library(str2double(state.session.sourceIndex));
state=append(state,struct("role",role,"shape",item.shape),0,"electrode import");
end

function state=selectGroup(state,name,~)
state.session.sourceGroup=name;
if name=="Connected regions"
    state.session.library=state.session.connected;
else
    entries=state.session.catalog;
    groups=iontophoresis_design.workbench.sourceGroups(entries);
    state.session.library=entries(groups==name);
end
state.session.sourceIndex="1";
state.session.revision=state.session.revision+1;
end

function state=pickChanged(state,value,ctx)
state=pickAt(state,value.points(value.selectedIndex,:),ctx);
end

function state=pickAt(state,point,~)
items=state.session.library;
frame=iontophoresis_design.workbench.boardFrame(items);
xy=frame.origin+(point-1)*frame.unit;
hit=find(arrayfun(@(e) isinterior(e.shape,xy(1),xy(2)),items));
if ~isempty(hit)
    [~,k]=min(arrayfun(@(e) area(e.shape),items(hit)));
    state.session.sourceIndex=string(hit(k));
end
end

function drawSource(axesById,m)
ax=axesById.main;
cla(ax);
if isempty(m.library)
    title(ax,"Open a DXF to preview closed regions");
    return
end
frame=iontophoresis_design.workbench.boardFrame(m.library);
selected=str2double(m.sourceIndex);
hold(ax,"on");
paths=cell(numel(m.library),1);
for j=1:numel(m.library)
    [x,y]=boundary(m.library(j).shape);
    paths{j}=[([x y]-frame.origin)/frame.unit+1;NaN NaN];
end
xy=vertcat(paths{:});
line(ax,xy(:,1),xy(:,2),"Color",[0.48 0.48 0.48]);
shape=translate(scale(translate(m.library(selected).shape,-frame.origin),1/frame.unit,[0 0]),[1 1]);
plot(ax,shape,"FaceColor",[0.08 0.53 0.72],"FaceAlpha",0.6,"EdgeColor",[0 0.28 0.54]);
hold(ax,"off");
axis(ax,"equal");
xlim(ax,[1 frame.size(2)]); ylim(ax,[1 frame.size(1)]);
ticks=linspace(1,frame.size(2),5);
xticks(ax,ticks); xticklabels(ax,compose("%.4g",frame.origin(1)+(ticks-1)*frame.unit));
ticks=linspace(1,frame.size(1),4);
yticks(ax,ticks); yticklabels(ax,compose("%.4g",frame.origin(2)+(ticks-1)*frame.unit));
xlabel(ax,"x (mm)"); ylabel(ax,"y (mm)");
entry=m.library(selected);
heading=compose("Selected region %d · %.4g mm²",selected,area(entry.shape));
if isfield(entry,"parent") && entry.parent>0
    heading=heading+compose(" · contour %d inside #%d",entry.region,entry.parent);
end
title(ax,heading);
end

function state=createPad(state,ctx)
s=state.session;
radius=0;
if s.primitive=="Circle"
    if s.radius<=0
        ctx.alert("Radius must be positive.","Circle");
        return
    end
    radius=s.radius;
    t=(0:255)'*2*pi/256;
    shape=polyshape(radius*cos(t),radius*sin(t));
else
    if min(s.width,s.height)<=0
        ctx.alert("Width and height must be positive.","Rectangle");
        return
    end
    shape=polyshape(s.width*[-1 1 1 -1]/2,s.height*[-1 -1 1 1]/2);
end
state=append(state,struct("role","Unassigned","shape",shape),radius,"draw");
end
function state=append(state,new,radius,edit)
state=remember(state,edit);
for k=1:numel(new)
    new(k).radius=radius;
end
if isempty(state.session.pads)
    state.session.pads=new;
else
    state.session.pads=[state.session.pads,new];
end
state.session.selectedPads=numel(state.session.pads)-numel(new)+1:numel(state.session.pads);
state.session.pad=string(state.session.selectedPads(1));
state=invalidate(state);
end
function state=assignRole(state,v,~)
i=str2double(state.session.pad);
if state.session.pads(i).role==string(v), return, end
state=remember(state,"terminal change");
state.session.pads(i).role=string(v);
state=invalidate(state);
end
function state=moveX(state,v,~)
i=str2double(state.session.pad);
[x,~]=centroid(state.session.pads(i).shape);
state=move(state,i,[v-x 0]);
end
function state=moveY(state,v,~)
i=str2double(state.session.pad);
[~,y]=centroid(state.session.pads(i).shape);
state=move(state,i,[0 v-y]);
end
function state=move(state,i,delta,record)
if ~any(delta), return, end
if nargin<4 || record
    state=remember(state,"move");
end
state.session.pads(i).shape=translate(state.session.pads(i).shape,delta);
state=invalidate(state);
end
function state=duplicate(state,~)
state=remember(state,"duplicate");
pad=state.session.pads(str2double(state.session.pad));
[xb,~]=boundingbox(pad.shape);
pad.shape=translate(pad.shape,[1.2*diff(xb) 0]);
state.session.pads(end+1)=pad;
state.session.pad=string(numel(state.session.pads));
state.session.selectedPads=numel(state.session.pads);
state=invalidate(state);
end
function state=deletePad(state,~)
state=remember(state,"delete");
i=str2double(state.session.pad);
state.session.pads(i)=[];
state.session.pad=string(max(1,min(i,numel(state.session.pads))));
state.session.selectedPads=[];
if ~isempty(state.session.pads), state.session.selectedPads=str2double(state.session.pad); end
state=invalidate(state);
end
function state=swapSubtractOrder(state,~)
if numel(state.session.selectedPads)==2
    state.session.selectedPads=fliplr(state.session.selectedPads);
    state.session.pad=string(state.session.selectedPads(1));
end
end

function state=subtractPads(state,ctx)
selection=state.session.selectedPads;
if numel(selection)~=2, return, end
first=selection(1);
second=selection(2);
pad=state.session.pads(first);
cut=subtract(pad.shape,state.session.pads(second).shape);
if area(cut)<=0 || abs(area(cut)-area(pad.shape))<=eps(area(pad.shape))
    ctx.alert("Select a cutter that overlaps and leaves part of the first electrode.","Subtract electrodes");
    return
end
state=remember(state,"subtract electrodes");
pad.shape=cut;
pad.radius=0;
state.session.pads(first)=pad;
state.session.pads(second)=[];
first=first-double(second<first);
state.session.pad=string(first);
state.session.selectedPads=first;
state=invalidate(state);
end

function state=clearBoard(state,~)
state=remember(state,"clear board");
state.session.pads=state.session.pads([]);
state.session.pad="1";
state.session.selectedPads=[];
state.session.rulerMM=[];
state=invalidate(state);
end

function state=remember(state,edit)
state.session.undoBoard{end+1}=boardSnapshot(state.session,edit);
state.session.redoBoard={};
end

function snapshot=boardSnapshot(s,edit)
snapshot=struct("edit",edit,"pads",{s.pads},"selected",s.pad,"selection",s.selectedPads,"frame",s.boardFrame,"rulerMM",s.rulerMM);
end

function state=undoBoard(state,~)
state=applyHistory(state,"undoBoard","redoBoard");
end

function state=redoBoard(state,~)
state=applyHistory(state,"redoBoard","undoBoard");
end

function state=applyHistory(state,source,destination)
if isempty(state.session.(source)), return, end
previous=state.session.(source){end};
state.session.(destination){end+1}=boardSnapshot(state.session,previous.edit);
state.session.(source)(end)=[];
state.session.pads=previous.pads;
state.session.pad=previous.selected;
state.session.selectedPads=previous.selection;
state.session.boardFrame=previous.frame;
if previous.edit=="clear board", state.session.rulerMM=previous.rulerMM; end
state=invalidate(state);
end

function state=invalidate(state)
state.session.boardFrame=iontophoresis_design.workbench.boardFrame(state.session.pads,state.session.boardFrame);
state.session.gridHistory=[];
state.session.solveError="";
state.session.result=[];
state.session.revision=state.session.revision+1;
end
function state=exportDxf(state,ctx)
choice=ctx.chooseOutputFile(["*.dxf","AutoCAD DXF"],"electrode-layout.dxf");
if choice.Cancelled
    return
end
try
    iontophoresis_design.sourceFiles.writeLayout(choice.Value,state.session.pads);
    ctx.log("info","design.export.completed","Exported board contours.");
catch ME
    ctx.log("error","design.export.failed","DXF export failed.",Exception=ME);
    ctx.alert(ME.message,"DXF export failed");
end
end

function state=selectPad(state,indices,~)
state.session.selectedPads=indices(:).';
if ~isempty(indices)
    state.session.pad=string(indices(1));
end
end

function state=choosePad(state,value,ctx)
indices=str2double(value);
state=selectPad(state,indices(isfinite(indices)),ctx);
end

function state=centerBoard(state,~)
state=centerPads(state,1:numel(state.session.pads));
end

function state=centerSelected(state,~)
state=centerPads(state,state.session.selectedPads);
end

function state=rotateSelected(state,~)
indices=state.session.selectedPads;
angle=state.session.rotation;
if isempty(indices) || mod(angle,360)==0, return, end
shapes=[state.session.pads(indices).shape];
[x,y]=boundingbox(shapes);
pivot=[mean(x) mean(y)];
state=remember(state,"rotation");
for j=indices(:)'
    state.session.pads(j).shape=rotate(state.session.pads(j).shape,angle,pivot);
end
state=invalidate(state);
end

function state=centerPads(state,indices)
if isempty(indices), return, end
shapes=[state.session.pads(indices).shape];
vertices=vertcat(shapes.Vertices);
vertices=vertices(all(isfinite(vertices),2),:);
lo=min(vertices,[],1);
hi=max(vertices,[],1);
offset=-(lo/2+hi/2);
if all(abs(offset)<=8*eps(max(abs([lo;hi]),[],1))), return, end
state=remember(state,"center");
for k=indices
    state.session.pads(k).shape=translate(state.session.pads(k).shape,offset);
end
state=invalidate(state);
end

function state=dragPads(state,value,ctx)
frame=state.session.boardFrame;
if isfield(value,"reason") && value.reason=="draw"
    xy=frame.origin+(value.endpoints-1)*frame.unit;
    if state.session.boardTool=="Measure"
        state.session.rulerMM=xy;
        state.session.revision=state.session.revision+1;
        return
    end
    if state.session.primitive=="Circle"
        state.session.radius=norm(diff(xy));
        centre=xy(1,:);
    else
        dims=abs(diff(xy));
        if any(dims==0), return, end
        state.session.width=dims(1);
        state.session.height=dims(2);
        centre=mean(xy,1);
    end
    state=createPad(state,ctx);
    i=numel(state.session.pads);
    state=move(state,i,centre,false);
    return
end
if isfield(value,"selectedIndices")
    state.session.selectedPads=value.selectedIndices(:).';
else
    state.session.selectedPads=value.selectedIndex;
end
if isequal(value.points,frame.points)
    state.session.pad=string(value.selectedIndex);
    return
end
state=remember(state,"move");
for i=1:numel(state.session.pads)
    delta=(value.points(i,:)-frame.points(i,:))*frame.unit;
    if any(delta~=0)
        state.session.pads(i).shape=translate(state.session.pads(i).shape,delta);
    end
end
state.session.pad=string(value.selectedIndex);
state=invalidate(state);
end

function state=placeAt(state,point,ctx)
if state.session.boardTool=="Measure", return, end
if state.session.boardTool~="Draw"
    state.session.selectedPads=[];
    return
end
frame=state.session.boardFrame;
n=numel(state.session.pads);
state=createPad(state,ctx);
if numel(state.session.pads)>n
    xy=frame.origin+(point-1)*frame.unit;
    state=move(state,n+1,xy,false);
end
end
