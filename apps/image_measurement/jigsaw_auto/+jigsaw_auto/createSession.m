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
s.style="Squares";
s.picking=false;
s.rows=2;
s.columns=3;
s.seed=17;
s.first=1;
s.second=2;
end
