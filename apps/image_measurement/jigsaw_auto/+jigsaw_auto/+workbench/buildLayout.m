function layout=buildLayout()
files=labkit.app.layout.fileList("photos",Label="Puzzle photos",Bind="project.sources", ...
    SelectionBind="session.selection",SourceRole="photo",SourceIdPrefix="photo", ...
    ChooseLabel="Add photos",Filters=["*.jpg;*.jpeg;*.png;*.bmp;*.tif;*.tiff" "Puzzle photos"]);
art=labkit.app.layout.fileList("artwork",Label="Optional reference",Bind="project.reference", ...
    SourceRole="art",SourceIdPrefix="art",SelectionMode="single",MaxFiles=1, ...
    ChooseLabel="Choose artwork",Filters=["*.jpg;*.jpeg;*.png;*.bmp;*.tif;*.tiff" "Artwork"]);
inputs=labkit.app.layout.tab("inputs","Assemble",{labkit.app.layout.section("tiles","Photos or cutouts",{files, ...
    labkit.app.layout.button("freeform","Join fragments or strips",@freeform,BusyMessage="Comparing torn edges"), ...
    labkit.app.layout.button("example","Try six tiles",@example)}),labkit.app.layout.section("guide","Completed artwork", ...
    {art,labkit.app.layout.button("clearArt","Remove reference",@clearArt)})});
create=labkit.app.layout.tab("create","Create",{labkit.app.layout.section("puzzle","Cut a complete image",{ ...
    labkit.app.layout.field("style",Kind="choice",Label="Cut style",Choices=["Squares" "Tabs" "Torn"],Bind="session.style"), ...
    labkit.app.layout.field("rows",Kind="numeric",Label="Rows (2–8)",Bind="session.rows",Limits=[2 8]), ...
    labkit.app.layout.field("columns",Kind="numeric",Label="Columns (2–8)",Bind="session.columns",Limits=[2 8]), ...
    labkit.app.layout.field("seed",Kind="numeric",Label="Shuffle seed",Bind="session.seed",Limits=[0 4294967295]), ...
    labkit.app.layout.button("generate","Shuffle, solve and grade",@generate,BusyMessage="Solving shuffled pieces"), ...
    labkit.app.layout.field("grade",Kind="readonly",Label="Result")})});
review=labkit.app.layout.tab("review","Check joins",{labkit.app.layout.section("joins","Inspect a join",{ ...
    labkit.app.layout.group("stages",{ ...
        labkit.app.layout.button("detect","Mask",@mask), ...
        labkit.app.layout.button("align","Pieces",@pieces), ...
        labkit.app.layout.button("assembly","Board",@board)},Layout="horizontal"), ...
    labkit.app.layout.group("browse",{labkit.app.layout.button("previous","Previous",@previous),labkit.app.layout.button("next","Next",@next)},Layout="horizontal"), ...
    labkit.app.layout.field("score",Kind="readonly",Label="Selected join"), ...
    labkit.app.layout.button("reject","Exclude pair and solve",@reject,BusyMessage="Searching without this join"), ...
    labkit.app.layout.field("note",Kind="readonly",Label="Evidence")})});
repair=labkit.app.layout.tab("repair","Repair",{ ...
    labkit.app.layout.section("constraint","Lock neighbors and export",{ ...
    labkit.app.layout.button("numbers","Pick two pieces on board",@numbers), ...
    labkit.app.layout.group("pair",{ ...
    labkit.app.layout.field("first",Kind="numeric",Label="First",Bind="session.first",Limits=[1 2147483647]), ...
    labkit.app.layout.field("second",Kind="numeric",Label="Second",Bind="session.second",Limits=[1 2147483647])},Layout="horizontal"), ...
    labkit.app.layout.group("changes",{ ...
    labkit.app.layout.button("require","Lock and solve",@require,BusyMessage="Applying required neighbors"), ...
    labkit.app.layout.button("undo","Undo",@undo)},Layout="horizontal"), ...
    labkit.app.layout.field("locks",Kind="readonly",Label="Locked pairs"), ...
    labkit.app.layout.group("tools",{ ...
    labkit.app.layout.button("rotateBoard","Rotate left 90°",@rotateLeft), ...
    labkit.app.layout.button("smooth","Blend seams",@smooth)},Layout="horizontal"), ...
    labkit.app.layout.button("exportImage","Save PNG",@saveImage)})});
pick=labkit.app.interaction.regionSelection("pick",@region,Axis="canvas", ...
    OnBackgroundPressed=@selectJoin);
canvas=labkit.app.layout.plotArea("board",@jigsaw_auto.workbench.draw,AxisIds=["canvas" "detail"], ...
    Layout="stack",RowWeights=[4 1],Interactions={pick});
layout=labkit.app.layout.workbench({inputs,create,review,repair},HeaderAction=labkit.app.layout.button("solve","Solve puzzle",@solve, ...
    BusyMessage="Comparing cuts and artwork"),Workspace=labkit.app.layout.workspace(canvas,Title="Assembly"));
end

function state=clearArt(state,~)
state.project.reference=labkit.app.source.emptyRecords();
state.session=jigsaw_auto.createSession(state.project);
end

function state=example(state,~)
s=jigsaw_auto.createSession(state.project);
s.result=jigsaw_auto.assembly.exampleBoard();
s.note="Six generated tiles. Compare the two color strips at the highlighted join.";
s.revision=state.session.revision+1;
state.session=s;
end

function state=solve(state,context)
paths=labkit.app.source.paths(state.project.sources);
art=[];
if ~isempty(state.project.reference)
    art=char(labkit.app.source.paths(state.project.reference));
end
[stage,advance]=jigsaw_auto.assembly.progress(@publish);
R=jigsaw_auto.assembly.solveImages(paths,stage,@reportProgress,@observe,art);
s=jigsaw_auto.createSession(state.project);
s.result=jigsaw_auto.assembly.reviewBoard(R);
s.revision=state.session.revision+1;
s.note=compose("%d pieces · %.1f s. Inspect the cuts and artwork.",nnz(R.layout),R.elapsed);
if ~isempty(art)
    s.note=s.note+" "+string(R.referenceInfo.message);
elseif all(R.layout(:)>0)
    turns=jigsaw_auto.assembly.sceneTurn(R.image);
    if turns>0
        s.result.board=jigsaw_auto.assembly.turnBoard(R.layout,turns);
        s.result.image=rot90(R.image,turns);
        s.result.labels=rot90(R.labels,turns);
        s.result=jigsaw_auto.assembly.describeJoins(s.result);
        s.note="Sky cue: rotated "+string(90*turns)+"° left. Check before export.";
    end
end
if any(R.layout(:)==0)
    s.note=compose("%d pieces · %d possible gaps. Check Mask for missed pieces.", ...
        nnz(R.layout),nnz(R.layout==0));
end
if isempty(s.result.matrix)
    s.note=s.note+" No contact scores for correction.";
end
state.session=s;
advance(1)
    function reportProgress(fraction)
        advance(.96*fraction)
    end
    function publish(message)
        context.log("info","jigsaw.assembly.progress",message,Audience="user");
    end
    function observe(varargin)
        % Request accepted observations from the original solver.
    end
end

function state=generate(state,~)
paths=labkit.app.source.paths(state.project.reference);
if isempty(paths),paths=labkit.app.source.paths(state.project.sources);end
old=state.session;
r=jigsaw_auto.assembly.challenge(paths(1),[old.rows old.columns],old.seed,old.style);
s=jigsaw_auto.createSession(state.project);
s.style=old.style;s.rows=old.rows;s.columns=old.columns;s.seed=old.seed;
s.result=r;
s.note=r.score.summary;
s.revision=old.revision+1;
state.session=s;
end

function state=freeform(state,context)
[stage,advance]=jigsaw_auto.assembly.progress(@publish);
stage("Finding foreground");
[cuts,rim]=jigsaw_auto.sourceFiles.fragments(labkit.app.source.paths(state.project.sources));
stage("Matching cuts");
r=jigsaw_auto.assembly.photoFragments(cuts,rim,advance);
s=jigsaw_auto.createSession(state.project);
s.result=r;
s.note=compose("Fragments %d · Groups %d · Scale %.2f–%.2f", ...
    numel(r.groups),numel(unique(r.groups)),min(r.scale),max(r.scale));
if isfield(r,'stripPath')
    if r.readingCue
        s.note=compose("%d strips · Text direction estimated",numel(r.groups));
    else
        s.note=compose("%d strips · Check page rotation",numel(r.groups));
    end
    uncertain=any(r.stripPath.blank(r.pairs),2);
    if any(uncertain)
        s.seam=find(uncertain,1);
        s.note=compose("%s · %d blank",r.stripPath.source,nnz(r.stripPath.blank));
    else
        [~,s.seam]=min(r.stripAdvantage);
    end
elseif isfield(r,'stems')
    if r.readingCue
        s.note=compose("%d pieces · Text direction estimated",numel(r.groups));
    else
        s.note=compose("%d pieces · Check page rotation",numel(r.groups));
    end
elseif ~isempty(cuts.frame)
    s.note=compose("%d pieces · Groups %d · Correction %.1f°. Check Mask.", ...
        numel(r.groups),numel(unique(r.groups)),hypot(r.tilt(1),r.tilt(2)));
end
s.revision=state.session.revision+1;
state.session=s;
advance(1);
    function publish(message)
        context.log("info","jigsaw.assembly.progress",message,Audience="user");
    end
end

function state=numbers(state,~)
r=state.session.result;
if isfield(r,'groups') && ~isempty(r.pairs)
    pair=r.pairs(state.session.seam,:);
    state.session.first=pair(1);
    state.session.second=pair(2);
end
state.session.mode="Numbers";
state.session.picking=false;
end

function state=rotateLeft(state,~)
s=state.session;r=s.result;

if ~isempty(r.board)
    r.image=rot90(r.image);
    r.labels=rot90(r.labels);
    r.board=jigsaw_auto.assembly.turnBoard(r.board,1);
    if isfield(r,'truth'),r.truth=jigsaw_auto.assembly.turnBoard(r.truth,1);end
    r=jigsaw_auto.assembly.describeJoins(r);
else
    r=jigsaw_auto.assembly.turnFragments(r,1);
end
s.previous=s.result;
s.result=r;
% Only a new grid changes the order of the seam list.
if ~isfield(r,'groups')
    s.seam=1;
end
s.mode="Board";s.clean=[];s.smooth=false;
s.revision=s.revision+1;s.note="Rotated the output 90° left.";
state.session=s;
end

function state=previous(state,~)
state.session.seam=max(1,state.session.seam-1);
end

function state=next(state,~)
state.session.seam=min(numel(state.session.result.cost),state.session.seam+1);
end

function state=reject(state,~)
s=state.session;
[result,message]=jigsaw_auto.assembly.reconsider(s.result,s.seam);
state.session=revision(s,result,message);
end

function state=require(state,~)
s=state.session;
[result,message]=jigsaw_auto.assembly.reconsider(s.result,s.seam,[s.first s.second]);
state.session=revision(s,result,message);
end

function s=revision(s,result,message)
s.mode="Board";
s.previous=s.result;
s.seam=max(1,min(s.seam,numel(result.cost)));
s.result=result;
s.note=message;
s.smooth=false;
s.clean=[];
s.revision=s.revision+1;
end

function state=undo(state,~)
s=state.session;
s.mode="Board";
s.result=s.previous;
s.previous=[];
s.seam=1;
s.note="Restored the previous board and exclusions.";
s.clean=[];
s.smooth=false;
s.revision=s.revision+1;
state.session=s;
end

function state=smooth(state,~)
s=state.session;
if isempty(s.clean)
    if isfield(s.result,'stripPath')
        s.clean=s.result.image;
        path=s.result.stripPath;
        if isfield(path,'tableCenter')
            s.clean=jigsaw_auto.assembly.balanceLighting(s.result);
        elseif isfield(path,'samples') && path.paper
            s.clean=jigsaw_auto.assembly.levelPaper(s.clean,s.result.turns);
        end
    elseif isfield(s.result,'sheetSize')
        s.clean=jigsaw_auto.assembly.paintFaces(s.result,s.result.sheetSize,true);
    elseif isfield(s.result,'groups')
        s.clean=jigsaw_auto.reconstruction.bridgeGaps(s.result);
    else
        s.clean=jigsaw_auto.reconstruction.smoothSeams(s.result.image,s.result.labels,s.result.board);
    end
end
s.smooth=~s.smooth;
s.mode="Board";
state.session=s;
end

function state=saveImage(state,context)
choice=context.chooseOutputFile(["*.png" "PNG image"],"assembly.png");
if choice.Cancelled,return,end
pixels=state.session.result.image;
if state.session.smooth,pixels=state.session.clean;end
imwrite(pixels,choice.Value,'png');
state.session.note="Saved the assembled image without review labels.";
end

function state=region(state,box,context)
state=selectJoin(state,box(1:2)+box(3:4)/2,context);
end

function state=selectJoin(state,point,~)
if isempty(point),return,end
r=state.session.result;
if state.session.mode=="Numbers"
    x=round(point(1));
    y=round(point(2));
    if x<1 || y<1 || x>size(r.labels,2) || y>size(r.labels,1)
        return
    end
    id=double(r.labels(y,x));
    if id==0
        return
    end
    if state.session.picking
        if id==state.session.first
            return
        end
        state.session.second=id;
        state.session.picking=false;
    else
        state.session.first=id;
        state.session.picking=true;
    end
    state.session.revision=state.session.revision+1;
    return
end
if isfield(r,'groups')
    centers=(r.centers(r.pairs(:,1))+r.centers(r.pairs(:,2)))/2;
    [~,state.session.seam]=min(abs(centers-complex(point(1),point(2))));
    return
end
[y,x]=ind2sub(size(r.board),r.joins);
pitch=size(r.image,1)/size(r.board,1);
centers=([mean(x,2) mean(y,2)]-.5)*pitch+.5;
[~,state.session.seam]=min(sum((centers-reshape(point,1,2)).^2,2));
end

function state=mask(state,~)
state.session.mode="Mask";
end

function state=pieces(state,~)
state.session.mode="Pieces";
end

function state=board(state,~)
state.session.mode="Board";
end
