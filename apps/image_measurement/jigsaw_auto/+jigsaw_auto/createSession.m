function s=createSession(~)
s.selection=labkit.app.event.ListSelection();
s.result=[];
s.previous=[];
s.seam=1;
s.mode="Board";
s.note="Solve a puzzle to inspect its joins.";
s.smooth=false;
s.clean=[];
s.revision=0;
end
