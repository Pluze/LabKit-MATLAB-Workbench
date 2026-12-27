function view=present(state)
s=state.session;
r=s.result;
ready=~isempty(r);
hasJoin=ready && ~isempty(r.cost);
free=ready && isfield(r,'groups');
canCorrect=free || (hasJoin && ~isempty(r.matrix) && size(r.matrix,1)==4*nnz(r.board));
score="Solve first to inspect a seam.";
if free && ~hasJoin
    score="No matching cuts. Check piece outlines.";
elseif hasJoin
    score=compose("Join %d of %d",s.seam,numel(r.cost));
    if isfield(r,'stripPath')
        score=score+" · "+jigsaw_auto.assembly.fragmentReason(r,s.seam);
    elseif isfinite(r.cost(s.seam))
        score=score+compose(" · cost %.2f",r.cost(s.seam));
        if free
            score=score+" · "+jigsaw_auto.assembly.fragmentReason(r,s.seam);
        elseif r.reciprocal(s.seam)
            score=score+" · mutual first choice";
        end
    end
end
view=labkit.app.view.Snapshot();
view=view.value("score",score).value("note",s.note);
view=view.enabled("detect",ready && ~isempty(r.foreground)).enabled("align",hasJoin);
view=view.enabled("assembly",ready);
view=view.enabled("solve",~isempty(state.project.sources)).enabled("reject",canCorrect && hasJoin && (s.mode=="Board" || s.mode=="Pieces"));
view=view.enabled("previous",s.mode~="Mask" && s.seam>1).enabled("next",s.mode~="Mask" && hasJoin && s.seam<numel(r.cost));
view=view.enabled("clearArt",~isempty(state.project.reference)).enabled("undo",~isempty(s.previous));
grade="Select one complete image in Assemble.";
locks="None";
if ready && isfield(r,'score'),grade=r.score.summary;end
if canCorrect && ~isempty(r.required)
    locks=strjoin(compose("%d + %d",r.required),", ");
end
view=view.value("grade",grade).value("locks",locks);
view=view.enabled("generate",~isempty(state.project.reference) || isscalar(state.project.sources));
view=view.enabled("freeform",~isempty(state.project.sources)).enabled("rotateBoard",ready);
view=view.enabled("require",canCorrect && ~(s.mode=="Numbers" && s.picking)).enabled("numbers",canCorrect);
view=view.enabled("smooth",hasJoin).enabled("exportImage",ready);
if s.mode=="Numbers" && s.picking
    view=view.text("numbers","Choose another first piece");
else
    view=view.text("numbers","Pick two pieces on board");
end
if free && isfield(r,'stripPath')
    if s.smooth
        view=view.text("smooth","Show joins");
    elseif isfield(r.stripPath,'tableCenter')
        view=view.text("smooth","Balance light");
    elseif isfield(r.stripPath,'samples') && r.stripPath.paper
        view=view.text("smooth","Level paper");
    else
        view=view.text("smooth","Preview PNG");
    end
elseif s.smooth
    view=view.text("smooth","Restore cuts");
elseif free && ~isfield(r,'sheetSize')
    view=view.text("smooth","Fill narrow gaps");
else
    view=view.text("smooth","Blend seams");
end
dims=[];
interactive=(hasJoin && s.mode=="Board") || s.mode=="Numbers";
if interactive,dims=size(r.labels);end
view=view.regionSelection("pick",ImageSize=dims,Enabled=interactive);
s.previous=[];
s.photoCount=numel(state.project.sources);
view=view.renderPlot("board",s,ViewRevision=s.mode+"-"+s.revision+"-"+s.seam+"-"+s.smooth+"-"+s.photoCount+"-"+s.first+"-"+s.second);
end
