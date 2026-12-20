function R=solveImages(paths,progress,advance,live,reference,policy)
if nargin<6,policy='auto';end
if nargin<5,reference=[];end
if nargin<4,live=[];end
% Optional third callback receives a stage-weighted fraction from 0 to 1.
if nargin<3,advance=@(~)[];end
% Fully native blind assembly. Only the supplied image files are read.
% R.layout uses 0 for a hole; 4*(piece-1)+rotation+1 otherwise.
if nargin<2,progress=@(s)fprintf('%s\n',s);end
if ischar(paths)||isstring(paths),paths=cellstr(paths);end
assert(~isempty(paths),'At least one image is required.');
timer=tic;ds=struct([]);
if isscalar(paths)
 advance(0);
 R=jigsaw_auto.assembly.largeSheet(paths{1},progress,advance,live,reference,[],policy);
 if isempty(reference) && strcmpi(policy,'auto') && isfield(R,'inspection') && ...
         R.inspection.table && size(R.centers,1)<=256
     R=jigsaw_auto.assembly.reviewSheet(R,paths{1},progress,live);
 end
 if ~isempty(R)
     R.elapsed=toc(timer);
     advance(1);
     return
 end
end
for i=1:numel(paths)
 advance(.15*(i-1)/numel(paths));progress(['Segmenting ' char(paths{i})]);d=jigsaw_auto.sourceFiles.observe(paths{i});if ~isempty(live),live('Detected foreground',d.sourceMask);end;if isempty(ds),ds=d;else,ds(i)=d;end
end
advance(.15);progress('Associating repeated observations');[entities,rep,identity,H]=jigsaw_auto.sourceFiles.Observations.associate(ds);n=size(rep,1);
if n<4,error('Fewer than four distinct pieces; global rectangular layout is underdetermined.');end
[im,m]=collect(ds,rep);
if ~isempty(live),live('Rectified observations',im);end
scans=arrayfun(@(i)ds(i).scan,rep(:,1));
largePhoto=~any(scans)&&n>=32;
mode='profile';
if largePhoto,mode='arc';end
[~,pf,pt]=jigsaw_auto.matching.match(im,m,mode,[]);
g=jigsaw_auto.assembly.LayoutSearch.grids(n,pf);
gap=inf;perimeter=0;
if ~isempty(g)
 perimeter=2*sum(g(1,2:3));
 gap=abs(nnz(pf<4.5)-perimeter);
end
complete=gap<=2;
% Every piece in a two-row rectangle must touch the boundary.
if complete&&~any(scans)
 flat=reshape(pf<4.5,4,[]);
 corners=nnz(any(flat&circshift(flat,1,1),1));
 if (g(1,2)==2&&any(~any(flat,1)))||corners<4
  complete=false;
 end
end
advanced=largePhoto&&gap<=max(sqrt(perimeter),.12*perimeter);
if ~complete&&~advanced,progress('Refining geometry for partial reconstruction');ds=improve(ds);[im,m]=collect(ds,rep);end
advance(.22);progress('Measuring contour, occupancy and color compatibility');trials=[];closedLoop=[];
if ~isempty(reference),progress('Checking reference coverage and match quality');end
info=jigsaw_auto.matching.referenceLayout(im,reference,live,[]);
if strcmp(info.status,'guided')
 advance(.32);L=info.layout;
 advance(.75);[C,f,t,E]=jigsaw_auto.matching.match(im,m,'arc');rel=.5;complete=true;method='Reference assignment';
elseif advanced
 [L,C,f,t,E,im,m,closedLoop,ds]=jigsaw_auto.assembly.photoSolve(ds,rep,pf,pt,progress,advance,live);rel=.5;complete=true;method='subpixel contour + region + camera bundle';
elseif complete&&all(scans)
 [C,f,t,E]=jigsaw_auto.matching.match(im,m,'profile',@(x)advance(.22+.32*x),live);if ~isempty(live),live('Pair costs',C);end;advance(.55);progress('Searching rectangular layouts');rel=.25;[L,~]=jigsaw_auto.assembly.LayoutSearch.full(C,f,rel,4500,2);method='orthographic profile';
elseif complete&&any(scans)
 pars=cell(numel(ds),numel(ds));
 for a=1:numel(ds),if ds(a).scan,continue,end
  for b=1:numel(ds),if ~ds(b).scan,continue,end
   count=sum(cellfun(@(e)any(e(:,1)==a)&&any(e(:,1)==b),entities));if count<4,continue,end
   p=jigsaw_auto.sourceFiles.Observations.calibrate(ds(a),ds(b));if ~isempty(p),pars{b,a}=p;end
  end
 end
 pars=vertcat(pars{:});
 if ~isempty(pars)
  p=mean(pars,1);for k=1:n,if ~scans(k),a=jigsaw_auto.sourceFiles.Observations.apply(im{k},p);for ch=1:3,b=a(:,:,ch);b(~m{k})=1;a(:,:,ch)=b;end;im{k}=a;end,end
 end
 [C,f,t,E]=jigsaw_auto.matching.match(im,m,'profile',@(x)advance(.22+.32*x),live);if ~isempty(live),live('Pair costs',C);end;advance(.55);progress('Searching rectangular layouts');rel=.25;[L,~]=jigsaw_auto.assembly.LayoutSearch.full(C,f,rel,4500,2);[L,~]=jigsaw_auto.assembly.LayoutSearch.lns(L,C,f,rel,100);method='mixed-profile candidate';
else
 [C,f,t,E]=jigsaw_auto.matching.match(im,m,'arc',@(x)advance(.22+.32*x),live);if ~isempty(live),live('Pair costs',C);end;advance(.55);rel=.65;
 if complete
  % Use the same border evidence for routing and ranking rectangular grids.
  % The arc descriptors still determine the cost of each individual seam.
  progress('Full layout multi-order beam search');[L,~]=jigsaw_auto.assembly.LayoutSearch.full(C,f,rel,3500,3,4,pf);if isempty(L),error('No consistent rectangular candidate.');end
  advance(.72);progress('Refining layout');[L,energy]=jigsaw_auto.assembly.LayoutSearch.lns(L,C,f,rel,55);method='arc and occupancy';
  [S,~,~]=jigsaw_auto.assembly.LayoutSearch.states(C,f,rel);v=jigsaw_auto.assembly.LayoutSearch.residual(L,S);bad=max(v(:))>max(3,3.7*median(v(:)));
  for i=1:numel(ds),if ds(i).scan,continue,end
   [~,e]=jigsaw_auto.geometry.PieceGeometry.plane(ds(i).quad,ds(i).centers,.02*ones(numel(ds(i).im),1));if ~isempty(e)&&max(e)>.35,bad=true;end
  end
  if bad
   progress('Rechecking inconsistent geometry against camera plane');alt=improve(ds);[ai,am]=collect(alt,rep);[AC,af,at,AE]=jigsaw_auto.matching.match(ai,am,'arc');[AL,~]=jigsaw_auto.assembly.LayoutSearch.full(AC,af,rel,3500,3,4,pf);
   if ~isempty(AL)
    [AL,ae]=jigsaw_auto.assembly.LayoutSearch.lns(AL,AC,af,rel,55);
    if ae<energy,ds=alt;im=ai;m=am;C=AC;f=af;t=at;E=AE;L=AL;method=[method ' + geometry recheck'];end
   end
  end
 else
  progress('Joint sparse layout and missing-cell search');[~,ff,~]=jigsaw_auto.matching.match(im,m,'profile',[]);f=(f+ff)/2;[L,~,trials]=jigsaw_auto.assembly.LayoutSearch.sparse(C,f,t,6000,@(x)advance(.55+.39*x),live,im);rel=.55;method='sparse joint layout';
 end
end
if isempty(L),error('Could not infer a layout candidate from these observations.');end
review=[];
if ~isempty(closedLoop)
 review=closedLoop.review;
elseif complete && ~strcmp(info.status,'guided') && all(L(:)>0)
 [L,review]=jigsaw_auto.assembly.reviewPhoto(L,C,E);
end
[L,info]=jigsaw_auto.assembly.orientLayout(L,info);
if info.turn && ~isempty(closedLoop)
 for field={'region','cycle','learnedMap'}
  key=field{1};closedLoop.(key)=rot90(closedLoop.(key),info.turn);
 end
 closedLoop.finalLayout=L;
 pose=rot90(closedLoop.finalBundle.pose,info.turn);
 for j=1:info.turn,pose=cat(3,pose(:,:,2),-pose(:,:,1),pose(:,:,3));end
 closedLoop.finalBundle.pose=pose;
end
assert(isequal(sort(ceil(L(L>0)/4)),(1:n)'),'Assembly must place every entity exactly once.');
if ~isempty(live),live('Candidate layout',im,L);end
advance(.95);progress('Rendering and collecting diagnostics');[S,~,~]=jigsaw_auto.assembly.LayoutSearch.states(C,f,rel);residual=jigsaw_auto.assembly.LayoutSearch.residual(L,S);[image,labels]=jigsaw_auto.reconstruction.render(im,m,L);
mode='complete candidate';if ~isempty(reference),mode=info.message;end;if ~complete,mode='sparse candidate';end
R=struct('review',review,'referenceInfo',info,'guided',strcmp(info.status,'guided'),'layout',L,'im',{im},'mask',{m},'groups',ds,'entities',{entities},'representatives',rep,'identity',identity,'hypotheses',{H},'cost',C,'flat',f,'types',t,'edges',E,'residual',residual,'mode',mode,'method',method,'trials',trials,'elapsed',toc(timer),'image',image,'labels',labels,'closedLoop',closedLoop);
advance(1);
end
function ds=improve(ds),for i=1:numel(ds),ds(i)=jigsaw_auto.sourceFiles.observe(ds(i).path,ds(i));end,end
function [im,m]=collect(ds,rep)
im=cell(size(rep,1),1);m=im;for k=1:size(rep,1),i=rep(k,1);j=rep(k,2);im{k}=ds(i).im{j};m{k}=ds(i).mask{j};end
end
