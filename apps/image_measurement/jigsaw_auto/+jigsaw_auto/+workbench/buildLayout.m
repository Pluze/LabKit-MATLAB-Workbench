function layout=buildLayout()
files=labkit.app.layout.fileList("photos",Label="Puzzle photos",Bind="project.sources", ...
    SelectionBind="session.selection",SourceRole="photo",SourceIdPrefix="photo", ...
    ChooseLabel="Add photos",Filters=["*.jpg;*.jpeg;*.png;*.bmp;*.tif;*.tiff" "Puzzle photos"]);
art=labkit.app.layout.fileList("artwork",Label="Optional reference",Bind="project.reference", ...
    SourceRole="art",SourceIdPrefix="art",SelectionMode="single",MaxFiles=1, ...
    ChooseLabel="Choose artwork",Filters=["*.jpg;*.jpeg;*.png;*.bmp;*.tif;*.tiff" "Artwork"]);
inputs=labkit.app.layout.tab("inputs","Assemble",{labkit.app.layout.section("tiles","1   Add photos of one puzzle",{files, ...
    labkit.app.layout.button("example","Try six tiles",@example)}),labkit.app.layout.section("guide","Completed artwork", ...
    {art,labkit.app.layout.button("clearArt","Remove reference",@clearArt)})});
review=labkit.app.layout.tab("review","Check joins",{labkit.app.layout.section("joins","2   Inspect the yellow seam",{ ...
    labkit.app.layout.group("stages",{ ...
        labkit.app.layout.button("detect","Mask",@mask), ...
        labkit.app.layout.button("align","Pieces",@pieces), ...
        labkit.app.layout.button("assembly","Board",@board)},Layout="horizontal"), ...
    labkit.app.layout.group("browse",{labkit.app.layout.button("previous","Previous",@previous),labkit.app.layout.button("next","Next",@next)},Layout="horizontal"), ...
    labkit.app.layout.field("score",Kind="readonly",Label="Local fit"), ...
    labkit.app.layout.button("reject","Wrong join · Reassemble",@reject,BusyMessage="Searching without this join"), ...
    labkit.app.layout.button("undo","Undo correction",@undo),labkit.app.layout.field("note",Kind="readonly",Label="Evidence")}), ...
    labkit.app.layout.section("output","3   Save the assembly",{labkit.app.layout.button("smooth","Blend seams",@smooth), ...
    labkit.app.layout.button("exportImage","Save PNG",@saveImage)})});
pick=labkit.app.interaction.regionSelection("pick",@region,Axis="canvas", ...
    OnBackgroundPressed=@selectJoin);
canvas=labkit.app.layout.plotArea("board",@jigsaw_auto.workbench.draw,AxisIds=["canvas" "detail"], ...
    Layout="stack",RowWeights=[4 1],Interactions={pick});
layout=labkit.app.layout.workbench({inputs,review},HeaderAction=labkit.app.layout.button("solve","Solve puzzle",@solve, ...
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
R=jigsaw_auto.assembly.solveImages(paths,stage,@(v)advance(.96*v),@observe,art);
s=jigsaw_auto.createSession(state.project);
s.result=jigsaw_auto.assembly.reviewBoard(R);
s.revision=state.session.revision+1;
s.note=compose("%d pieces · %.1f s. Inspect the cuts and artwork.",nnz(R.layout),R.elapsed);
if ~isempty(art),s.note=s.note+" "+string(R.referenceInfo.message);end
if isempty(s.result.matrix) || any(R.layout(:)==0)
    s.note=s.note+" No complete contact matrix for correction.";
end
state.session=s;
advance(1)
    function publish(message)
        context.log("info","jigsaw.assembly.progress",message,Audience="user");
    end
    function observe(varargin)
        % Request accepted observations from the original solver.
    end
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
s.mode="Board";
s.previous=s.result;
s.result=result;
s.note=message;
s.smooth=false;
s.clean=[];
s.revision=s.revision+1;
state.session=s;
end

function state=undo(state,~)
s=state.session;
s.mode="Board";
s.result=s.previous;
s.previous=[];
s.note="Restored the previous board and exclusions.";
s.clean=[];
s.smooth=false;
s.revision=s.revision+1;
state.session=s;
end

function state=smooth(state,~)
s=state.session;
if isempty(s.clean)
    s.clean=jigsaw_auto.reconstruction.smoothSeams(s.result.image,s.result.labels,s.result.board);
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
