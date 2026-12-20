function plausible=compactGrid(n)
% A two-to-one aspect ratio triggers extra evidence for longer boards.
% It never disqualifies a valid elongated layout.
if n<4,plausible=false;return,end
shortSide=ceil(sqrt(n/2)):floor(sqrt(n));
plausible=any(mod(n,shortSide)==0);
end
