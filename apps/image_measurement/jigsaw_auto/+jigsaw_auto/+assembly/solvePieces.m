function [R,image]=solvePieces(images,masks,grid,reference,live,policy,soft,audit,frameHint)
% Each centered tile occupies half its crop width. A larger grid may have
% holes. The optional composite uses observed pixels even with a reference.
if nargin < 9
    frameHint = [];
end
if nargin < 8
    audit = false;
end
if nargin < 6
    policy = 'auto';
end
if nargin < 5
    live = [];
end
if nargin < 4
    reference = [];
end
policy = validatestring(policy, {'auto','raster','fixedScale'});
fixed = strcmp(policy, 'fixedScale');
if fixed
    policy = 'auto';
end
auto = nargin < 3 || isempty(grid);
if auto
    grid = [];
else
    validateattributes(grid, {'numeric'}, {'vector','numel',2,'integer','positive'});
    grid = double(grid(:)');
end
tic0 = tic;
n = numel(images);
assert(iscell(images) && iscell(masks) && n >= 2, 'Provide at least two RGB tiles and masks.');
p = size(images{1},1)/2;
assert((auto || prod(grid) >= n) && numel(masks) == n && mod(p,4) == 0 && p >= 16)
assert(all(cellfun(@(x) isequal(size(x),[2*p 2*p 3]), images)) && ...
    all(cellfun(@(x) isequal(size(x),[2*p 2*p]), masks)), 'Nonuniform tile or mask sizes.');

% These inherited search budgets are not evidence about the pieces.
% Dense local exchanges grow quadratically. At 2048 pieces the directed
% edge matrix alone has 8192^2 entries, so ranking uses a shorter profile.
denseRepairLimit = 640;
shortProfileStart = 2048;
useDenseRepair = n <= denseRepairLimit;
useShortProfile = n >= shortProfileStart;
trace = [];
refined = 0;
joins = 0;
shift = [0 0];
support = 0;
fallback = false;
if ~auto && prod(grid) > n && ~isempty(reference)
    info = jigsaw_auto.matching.referenceLayout(images, [], live, grid);
    info.status = 'fallback';
    info.message = 'Blind fallback: incomplete grid';
else
    info = jigsaw_auto.matching.referenceLayout(images, reference, live, grid);
end
guided=strcmp(info.status,'guided');
splits=0;changed=0;
if guided
 L=info.layout;grid=size(L);groups=[];unanchored=0;
else
 if ~isempty(live),live('Extracting seam profiles',images(1:min(36,n)));end
 square=n>=4 && ~useShortProfile && strcmp(policy,'auto');
 if square
  ideal=false(2*p);q=p/2+(1:p);ideal(q,q)=true;
  square=all(cellfun(@(m)isequal(m,ideal),masks));
 end
 useSoft=nargin>=7 && any(isfinite(soft(:))) && strcmp(policy,'auto');
 [F,H,S,W,last,innerRow,folded,lip]=edges(images,masks,p,square,useShortProfile && useSoft);
 if ~isempty(live),evidence.height=single(H);evidence.color=jigsaw_auto.pixels.bytes(F);end
 % Exposure-independent seam texture for very low chromatic contrast.
 flat=~any(H(:,p/4+1:3*p/4),2);
 % Shared raster signatures distinguish aligned cuts from sampled photos.
 signatureAgreement = .90;
 exact = mean(ismember(S(:,1),S(:,2))) > signatureAgreement;
 progressive=useSoft && ~exact;
 if progressive
  valid=isfinite(soft(:,1));H(valid,:)=soft(valid,:);
  % Remove the shoulder offset independently from each edge.
  outer=[round(.08*p):round(.24*p) round(.76*p):round(.92*p)];
  H=movmean(H-median(H(:,outer),2),max(1,2*floor(p/64)+1),2);
  H(:,[1:floor(p/8) end-floor(p/8)+1:end])=0;
 end
 extrapolate=false;
 if square
  weak=false;
 else
 if exact
  W=W+(F-last)/3;
 else
  % Suppress edge antialiasing and exposed sidewall colour.
  F=movmean(W,3,2);
 end
 chrom=W-mean(W,3);
 % Empirical RMS thresholds in normalized [0,1] color units. Weak
 % chroma can still carry texture above the adjacent-sample noise floor.
 chromaFloor = .05;
 textureFloor = .025;
 chroma = sqrt(mean(chrom(:).^2));
 weak = chroma < chromaFloor;
 % Low chroma does not imply weak intensity structure. Preserve brightness
 % in the color descriptor on textured large sheets, but keep the more
 % conservative contour smoothing for weak chroma.
 useIntensity=false;
 if progressive
  texture=median(sqrt(mean(diff(last,1,2).^2,[2 3])));
  if useShortProfile && chroma<1/255
   extrapolate=jigsaw_auto.matching.predictableStrip(mean(W,3));
  end
  if weak && useShortProfile && texture>=textureFloor && nnz(folded)<=numel(folded)/2
   % Multiple crossings can create an apparent intensity jump at a lip.
   gradient=diff(mean(W,3),1,2);
   useIntensity=median(sqrt(mean(gradient.^2,2)))>chroma;
  end
 end
 if extrapolate
  % First and third interior samples estimate brightness at the cut.
  F=cutSignal(1.5*innerRow-.5*last);
 elseif weak && ~useIntensity
  lum=mean(W,3);lum=lum-mean(lum,2);
  F=movmean(chrom+min(.42,.002/max(eps,std(lum(:))))*lum,5,2);
 else
  F=normalizeColor(F);
 end
 end
 if auto
  f=find(mod(n,1:floor(sqrt(n)))==0);
  [~,ix]=min(abs(2*(f+n./f)-min(nnz(flat),2*n+2)));
  if ~exact||nnz(flat)>2*n+2||nnz(flat)<4*sqrt(n),ix=numel(f);end
  grid=[f(ix) n/f(ix)];
 end
 profile=mean(abs(H(:,p/4+1:3*p/4)),2);
 if ~square
 if extrapolate
  H(:,[1:p/4 3*p/4+1:p])=0;
 elseif progressive
  % Normalize appearance against the observed variation across seams.
  H=H*max(3,min(10,std(F(:))/max(.01,std(H(:)))));
  % Smooth artwork needs samples beyond the cast shadow and bevel.
  if texture<textureFloor
   F=movmean(last,5,2);
   H=movmean(H,5,2)/max(1,std(H(:))/.06);
  end
 else
  H=3*H;
 end
 if weak && ~exact && ~extrapolate
  H(:,[1:p/4 3*p/4+1:p])=0;
  H=movmean(H,3,2);
 end
 if progressive
  % Mix brightness with normalized chromaticity to avoid magnifying grey noise.
  if ~extrapolate,F=mixColor(F,movmean(W,3,2));end
  if fixed
   gain=1;scores=[];
  else
   % Preserve the deeper average for weak color or smooth artwork.
   % Otherwise compare against the first interior row on matched corners.
   shallow=[];
   if ~square && useShortProfile && ~weak && texture>=textureFloor
    narrow=movmean(innerRow,3,2);
    shallow=mixColor(normalizeColor(narrow),narrow);
   end
   [gain,scores,preferNear]=jigsaw_auto.matching.seamScale(F,H,shallow);
   if preferNear,F=shallow;end
  end
  if audit,trace.shapeGain=gain;trace.loopScores=scores;end
  H=H*gain;
  if extrapolate
   % Keep the two-point calibration sample stable. For matching use the
   % least-squares intercept at zero from depths one, two and three.
   F=cutSignal(W+innerRow-last);
   % Require recurring undercuts across pieces. Isolated reversals can
   % be raster noise. Keep calibration independent of this correction.
   if nnz(any(reshape(folded,4,[]),1))>n/2
    center=p/4+1:3*p/4;
    near=movmax(lip,3,2);
    smooth=movmean(H,3,2);
    h=H(:,center);localMean=smooth(:,center);
    h(near)=2*h(near)-localMean(near);
    H(:,center)=h;
   end
  end
 end
 A=[reshape(F,4*n,[]) H];B=[reshape(flip(F,2),4*n,[]) -fliplr(H)];
 fullA=A;fullB=B;
 if progressive
  if useShortProfile
   % Exclude the same corner samples as the fractional shift fit.
   cols=reshape(1:4*p,p,4);cols=cols(2:end-1,:);
   A=A(:,cols(:));B=B(:,cols(:));
  end
  A=reshape(mean(reshape(A,4*n,2,[]),2),4*n,[]);
  B=reshape(mean(reshape(B,4*n,2,[]),2),4*n,[]);
  % For single-crossing profiles retain native contour samples. Each
  % pair has unit weight in both the squared and absolute distances.
  detail=useShortProfile && nnz(folded)<=numel(folded)/2;
  if detail
   t=3*(p-2)/2;
   A=[A(:,1:t) fullA(:,3*p+2:end-1)/sqrt(2)];
   B=[B(:,1:t) fullB(:,3*p+2:end-1)/sqrt(2)];
   channelWeight=[ones(1,t) ones(1,p-2)/sqrt(2)];
   % Project out constant normal displacement on native profiles.
   % Preserve signed height for fractional fitting.
   A(:,t+1:end)=A(:,t+1:end)-mean(A(:,t+1:end),2);
   B(:,t+1:end)=B(:,t+1:end)-mean(B(:,t+1:end),2);
  end
 end
 end
 partner=zeros(4*n,1);margin=partner;
 count=min(8+8*progressive,4*n-4);candidates=zeros(4*n,count);cost=candidates;
 reserve=[];
 if square
  [allIdx,allCost,A,B]=jigsaw_auto.matching.squareEdges(F,innerRow,min(32,4*n-4));
  candidates=allIdx(:,1:count);cost=allCost(:,1:count);
  reserve=allIdx(:,count+1:end);
  partner=candidates(:,1);margin=1-cost(:,1)./max(eps,cost(:,2));
 else
 % Match complementary raster signatures before continuous profiles.
 [~,~,id]=unique(S(:));id=reshape(id,[],2);
 buckets=accumarray(id(:,2),(1:4*n)',[],@(x){x}, {[]});
 if weak,E=F;else,E=movmean(F,5,2);end;E=reshape(E,4*n,[]);Er=reshape(flip(reshape(E,4*n,p,3),2),4*n,[]);
 for a=find(~flat & exact)'
  if id(a,1)>numel(buckets),continue,end
  b=buckets{id(a,1)};b=b(ceil(b/4)~=ceil(a/4));
  if isempty(b),continue,end
  [v,o]=sort(sum((E(a,:)-Er(b,:)).^2,2));
  o=o(1:min(count,end));v=v(1:numel(o));
  candidates(a,:)=a;cost(a,:)=inf;cost(a,1:numel(o))=v;candidates(a,1:numel(o))=b(o);
  partner(a)=b(o(1));margin(a)=1;
  if numel(v)>1,margin(a)=1-v(1)/max(eps,v(2));end
 end
 % Every unresolved cut competes against all other pieces. Block only
 % the query dimension, so memory use does not change the candidate set.
 q=find(partner==0);
 blockSize=128;
 norms=sum(B.^2,2)';
 for j=1:blockSize:numel(q)
   z=q(j:min(j+blockSize-1,end));
   D=max(0,sum(A(z,:).^2,2)+norms-2*A(z,:)*B');
   if progressive && useShortProfile
    % Preserve the large-sheet absolute-distance ranking without a
    % preliminary squared-distance shortlist.
    for row=1:numel(z)
     err=abs(A(z(row),:)-B);
     if detail,err=err.*channelWeight;end
     D(row,:)=sum(err,2)'.^2/size(A,2);
    end
   end
   D(ceil(z/4)==ceil((1:4*n)/4))=inf;
   [v,o]=mink(D,count,2);
   candidates(z,:)=o;cost(z,:)=v;partner(z)=o(:,1);
   margin(z)=1-v(:,1)./max(eps,v(:,2));
 end
 end
 if audit,trace.coarse=candidates;end
 if progressive
  A=fullA;B=fullB;
  ambiguous=true(4*n,1);
  % Keep the mixed-resolution ranking on predominantly single-crossing cuts.
  if detail,ambiguous(:)=false;end
  refined=nnz(ambiguous);
  % Save coarse evidence for local repair without changing rigid groups.
  if useShortProfile && ~detail
   priorIdx=candidates(:,1:8);
   priorCost=cost(:,1:8)./max(eps,cost(:,1));
  end
  if refined
   [candidates(ambiguous,:),cost(ambiguous,:)]=jigsaw_auto.reconstruction.refineSeams(A(ambiguous,:),B,candidates(ambiguous,:),p,useShortProfile);
  end
  if audit,trace.refinedTop=candidates(:,1:8);end
  % Fuse calibrated strips and subpixel residuals before capacity projection.
  % Bound dense memory and leave the sparse high-count path intact.
  if n>256 && n<=1024 && all(isfinite(soft(:)))
   Q=jigsaw_auto.matching.stripCost(images,soft,jigsaw_auto.matching.contactModel(images,soft));
   rows=(1:4*n)';
   strip=double(Q(rows+(candidates-1)*4*n));
   scale=max(eps,median(cost,2));
   fused=log1p(cost./scale)+strip./max(1,median(abs(strip),2));
   [fused,ord]=sort(fused,2);
   candidates=candidates(rows+(ord-1)*4*n);
   cost=1+fused-fused(:,1);
  end
  [candidates,cost]=jigsaw_auto.matching.balanceEdges(candidates,cost);
  reserve=candidates(:,9:end);
  candidates=candidates(:,1:8);cost=cost(:,1:8);
  if audit,trace.balancedTop=candidates;end
  if useShortProfile,[candidates,cost]=jigsaw_auto.matching.gradientRank(A,B,candidates,cost);end
  partner=candidates(:,1);margin=1-cost(:,1)./max(eps,cost(:,2));
 end
 if ~isempty(live)
  evidence.firstPartner=partner;evidence.margin=margin;evidence.exact=exact;
  evidence.progressive=progressive;evidence.weak=weak;evidence.flat=flat;
 end
 if exact&&nnz(flat)<=2*n+2,margin(flat)=-1;end
 if ~isempty(live),live('Edge match margins',reshape(max(0,margin),[],4)');end
 if square || weak || ~exact || (useShortProfile && ~strcmp(policy,'raster'))
  large=progressive && useShortProfile;
  [partner,margin,splits]=jigsaw_auto.assembly.relink(partner,margin,candidates,cost,1+2*large,large);
 end
 shapes=sort(grid);
 if auto && ~exact,shapes=[f(:) n./f(:)];end
 measured=[];
 if auto && progressive && useShortProfile
  measured=jigsaw_auto.assembly.perimeterShape(profile,shapes);
  % Retain prior perimeter evidence only when this scale is inconclusive.
  if isempty(measured) && ~isempty(frameHint) && any(ismember(shapes,frameHint,'rows'))
   measured=frameHint;
  end
  if ~isempty(measured)
   grid=measured;shapes=measured;
  end
 end
 % Use perimeter evidence only when a flat tail separates from the bulk.
 border=[];
 if ~exact
  sorted=sort(profile);cut=2*sum(grid);
  if cut<numel(sorted) && (median(sorted)>3*sorted(cut) || ...
     (~isempty(measured) && sorted(cut)<sorted(cut+1) && median(sorted)>2*sorted(cut)))
   border=profile<=sorted(cut);margin(border)=-1;
  end
 end
 if auto && exact && nnz(flat)>=4*sqrt(n) && nnz(flat)<2*n+2
  half=nnz(flat)/2;rows=(1:floor(half/2))';cols=half-rows;
  gap=rows.*cols-n;gap(gap<0)=inf;[extra,k]=min(gap);
  if mod(half,1)==0 && extra>0 && extra<=ceil(sqrt(n)) && nnz(flat)~=2*sum(grid)
   grid=[rows(k) cols(k)];shapes=grid;
  end
 end
 if auto && progressive && grid(2)>3*grid(1) && isempty(border) && isempty(measured)
  % Compare compact alternatives only when exact factorization is implausible.
  rows=(ceil(sqrt(n/2)):ceil(sqrt(n)))';cols=max(rows,ceil(n./rows));
  [~,k]=min(rows.*cols-n+cols-rows);
  grid=[rows(k) cols(k)];shapes=grid;
 end
 graph=(square || progressive) && n>=8;
 rim=[];
 if progressive && useShortProfile,rim=profile;end
 assembly={partner,margin,grid,A,B,shapes,border,candidates,cost,graph,rim};
 [L,groups,unanchored,joins,anchored,partner]=assemble(assembly{:});
 if ~isempty(live),evidence.firstLayout=L;end
 if audit,trace.anchored=anchored;end
 partial = numel(L) > n;
 % Retry loop propagation when over a fifth of the pieces are detached.
 connectedTarget = .80;
 if progressive && ~partial && groups(1)<connectedTarget*n && ~useShortProfile
  % Rebuild only fragmented graphs with two further loop propagation rounds.
  [alt,confidence,removed]=jigsaw_auto.assembly.relink(partner,min(margin,.99),candidates,cost,3);
  confidence(margin<0)=-1;
  [trial,parts,left,extraJoins]=assemble(alt,confidence,grid,A,B,shapes,border,candidates,cost,true);
  originalSupport = combinedSupport(L, partner, alt);
  if combinedSupport(trial, partner, alt) > originalSupport
   joins = extraJoins;
   L = trial;
   groups = parts;
   unanchored = left;
   partner = alt;
   splits = splits + removed;
  end
 end
 grid=size(L);
 if ~partial && ((weak && groups(1)>n/2) || (progressive && ~useShortProfile))
  [trial,moves]=jigsaw_auto.assembly.repairLayout(L,A,B,partner,border);
  if ~progressive || jigsaw_auto.assembly.layoutSupport(trial,partner)>=jigsaw_auto.assembly.layoutSupport(L,partner)
   L=trial;changed=moves;
  end
 end
 if audit,trace.fine=candidates;trace.partner=partner;end
 support=jigsaw_auto.assembly.layoutSupport(L,partner);
 if auto && ~partial && progressive && ~useShortProfile && (groups(1)>n/2 || support>n)
  % Preserve a competitive raster solution when the refined graph fragments.
  base=jigsaw_auto.assembly.solvePieces(images,masks,[],[],[],'raster',[],audit);
  if numel(base.layout)==n && base.groups(1)>n/2 && isequal(sort(size(base.layout)),sort(size(L))) && ...
     jigsaw_auto.matching.seamEnergy(base.layout,A,B)<jigsaw_auto.matching.seamEnergy(L,A,B)
   trace=base.trace;L=base.layout;groups=base.groups;unanchored=base.residualCount;
   changed=base.reassigned;splits=base.splits;
   support=base.support;fallback=true;joins=0;
  end
 end
 if (progressive || square) && ~fallback && ~partial && ~anchored
  [L,shift]=jigsaw_auto.assembly.frameLayout(L,profile,partner);
  support=jigsaw_auto.assembly.layoutSupport(L,partner);
 end
end
if ~guided && progressive && ~partial && ~fallback && useDenseRepair && ...
   min(size(L))>=2 && groups(1)>n/2 && groups(1)<n
 trial=jigsaw_auto.assembly.squareRefine({L},A,B,partner,candidates,cost,border);
 if jigsaw_auto.assembly.layoutSupport(trial,partner)+sqrt(support)>=support && jigsaw_auto.matching.seamEnergy(trial,A,B)<jigsaw_auto.matching.seamEnergy(L,A,B)
  changed=changed+nnz(trial~=L);L=trial;support=jigsaw_auto.assembly.layoutSupport(L,partner);
 end
end
% On compact boards with a majority component, check the original
% normalization if the adaptive graph still has unresolved reciprocal links.
if ~guided && progressive && ~partial && ~fallback && useDenseRepair && ...
   gain~=1 && groups(1)>n/2 && groups(1)<n && support<nnz(partner(partner)==(1:4*n)')/2
 base=jigsaw_auto.assembly.solvePieces(images,masks,grid,[],[],'fixedScale',soft,audit);
 if jigsaw_auto.matching.seamEnergy(base.layout,A,B)<jigsaw_auto.matching.seamEnergy(L,A,B)
  trace=base.trace;L=base.layout;groups=base.groups;unanchored=base.residualCount;
  changed=base.reassigned;splits=base.splits;
  support=base.support;fallback=base.rasterFallback;joins=base.graphJoins;
  shift=base.frameShift;refined=base.refinedEdges;
 end
end
if ~guided && progressive && ~partial && ~fallback && ~useDenseRepair
 if audit,trace.beforeRepair=L;trace.profile=profile;end
 if large && ~detail
  % Keep the fine list first for swap proposals. Sparse affinities sum
  % the two votes when both scales support the same contact.
  candidates=[candidates priorIdx];cost=[cost priorCost];
 end
 % Reuse the shortlist for a stricter rigid assembly. Compare both
 % layouts with the same partner vector and protect connected regions.
 original=L;
 [L,moves]=jigsaw_auto.assembly.sparseRepair(L,candidates,cost,partner,large);
 if large && auto && changed==0
  previous=[];
  for sumMargins=[false true]
   [trial,parts,left,extra,fixedFrame,other]=assemble(assembly{:},true,sumMargins);
   if numel(trial)~=n || ~isequal(other,partner),continue,end
   offset=[0 0];
   if ~fixedFrame,[trial,offset]=jigsaw_auto.assembly.frameLayout(trial,profile,partner);end
   if isequal(original,trial) || isequal(previous,trial),continue,end
   previous=trial;
   [alt,m]=jigsaw_auto.assembly.sparseRepair(trial,candidates,cost,partner,true);
   [links,loops,component,shared] = jigsaw_auto.assembly.layoutSupport(L,partner);
   [newLinks,newLoops,newComponent,newShared] = jigsaw_auto.assembly.layoutSupport(alt,partner);
   % Summed margins need corroboration from adjacent closed squares.
   corroborated = (~sumMargins && newLoops > loops) || (sumMargins && newShared > shared);
   if newLinks > links && newComponent >= component && corroborated
    L=alt;moves=m;groups=parts;unanchored=left;joins=extra;shift=offset;
    if audit,trace.beforeRepair=trial;trace.anchored=fixedFrame;end
   end
  end
 end
 changed=changed+moves;
 support=jigsaw_auto.assembly.layoutSupport(L,partner);
end
if ~guided && square && ~partial && useDenseRepair && min(size(L))>=2
 seeds={L};
 if groups(1)<n
  % Opposite ordering and a quarter turn change the anchoring of tied merges.
  seeds{4}=[];
  for direction=1:3
   map=reshape(1:4*n,4,[]);
   if direction==1,map=flip(map,2);end
   if direction==2,[~,order]=sort(margin(1:4:end));map=map(:,order);end
   map=reshape(circshift(map,-direction,1),[],1);
  invMap=zeros(4*n,1);invMap(map)=1:4*n;
  trial=assemble(invMap(partner(map)),margin(map),grid,A(map,:),B(map,:),shapes,border,invMap(candidates(map,:)),cost(map,:),graph);
  seeds{direction+1}=jigsaw_auto.assembly.frameLayout(map(trial),profile,partner);
  end
 end
 if audit
  trace.square=struct('seeds',{seeds},'A',A,'B',B,'partner',partner,...
   'idx',candidates,'cost',cost,'reserve',reserve);
 end
 [L,primary]=jigsaw_auto.assembly.squareRefine(seeds,A,B,partner,candidates,cost);
 if audit,trace.primary=primary;end
 support=jigsaw_auto.assembly.layoutSupport(L,partner);
end
review=[];
if ~guided && ~partial && ~fallback && strcmp(policy,'auto') && ~fixed
 if audit,trace.beforeReview=L;end
 [L,review]=jigsaw_auto.assembly.reviewLayout(L,candidates,cost,partner,A,B,reserve,images,masks);
 changed=changed+review.moved;
 if review.accepted>0,support=jigsaw_auto.assembly.layoutSupport(L,partner);end
end
ids=ceil(L(L>0)/4);assert(isequal(sort(ids(:)),(1:n)'))
[L,info]=jigsaw_auto.assembly.orientLayout(L,info);
R=struct('review',review,'trace',trace,'refinedEdges',refined,'graphJoins',joins,'frameShift',shift,'support',support,'rasterFallback',fallback,'referenceInfo',info,'reassigned',changed,'splits',splits,'layout',L,'groups',groups,'residualCount',unanchored,'guided',guided,'elapsed',toc(tic0));
if ~isempty(live) && ~guided && exist('candidates','var') && exist('cost','var')
 % Preserve local proposals independently of the final global layout.
 R.localEdges=candidates;R.localCosts=cost;evidence.partner=partner;R.evidence=evidence;
end
if ~guided && progressive && useShortProfile && ~partial && ~fallback
 R.measuredFrame=measured;
 [~,R.closedSquares]=jigsaw_auto.assembly.layoutSupport(L,partner);
end
if nargout>1,image=jigsaw_auto.reconstruction.composeLayout(L,images,masks,live);end
end
function score = combinedSupport(layout, original, revised)
% Compare both boards under the same two graphs. Ties keep the incumbent.
score = jigsaw_auto.assembly.layoutSupport(layout, original) + ...
    jigsaw_auto.assembly.layoutSupport(layout, revised);
end

function F=cutSignal(samples)
% Halve DC amplitude while retaining the tangential brightness variation.
L=movmean(mean(samples,3),3,2);
F=repmat((L-mean(L,2)/2)/sqrt(3),1,1,3);
end

function F=normalizeColor(F)
ch=F-mean(F,3);
F=ch./(.12+sqrt(mean(sum(ch.^2,3),2)))+.35*F;
end

function F=mixColor(F,inner)
inner=inner-.5*mean(inner,3);
F=.5*(F+inner*(std(F(:))/max(eps,std(inner(:)))));
end

function [F,H,S,W,last,innerRow,folded,lip]=edges(images,masks,p,square,interior)
% Sample four directed strips by indexing the original crops. Process a
% bounded batch at a time and leave the full RGB arrays in their input type.
n=numel(images);N=4*n;F=zeros(N,p,3);H=zeros(N,p);S=zeros(N,2);W=F;last=F;innerRow=F;
folded=false(N,1);lip=false(N,p/2);
t=round(.23*p);w=round(.34*p);area=4*p^2;
weight=mod((1:t*p).^3,1000003);
index=reshape(1:area,2*p,2*p);
strips=zeros(2*w,p,4);patches=zeros(2*t,p/2,4);
for k=1:4
 strips(:,:,k)=index(p/2-w+1:p/2+w,p/2+(1:p));
 patches(:,:,k)=index(p/2-t+1:p/2+t,3*p/4+1:5*p/4);
 index=rot90(index);
end
for first=1:32:n
 ids=first:min(n,first+31);edgesInBatch=4*numel(ids);
 e=4*(first-1)+(1:edgesInBatch);offset=area*(0:numel(ids)-1);
 M=logical(cat(3,masks{ids}));
 tiles=images(ids);
 if ~all(cellfun(@(a)isa(a,class(tiles{1})),tiles))
  tiles=cellfun(@labkit.image.im2double,tiles,'UniformOutput',false);
 end
 I=cat(4,tiles{:});
 patch=reshape(double(M(patches(:)+offset)),[],edgesInBatch)-.5;
 S(e,:) = ([weight;-fliplr(weight)]*patch)';
 band=reshape(M(strips(:)+offset),2*w,[]);
 count=sum(band,1);H(e,:)=reshape(count-w,p,[])'/p;
 % For undercuts, sample the crossing closest to the signed area estimate.
 if interior && ~square
  [folded(e),lip(e,:)]=jigsaw_auto.matching.hasUndercut(band,p);
  % Avoid crossing a narrow stem into the background during RGB sampling.
  % The strip ends inside the tile, so its last rows remain eligible.
  band(1:end-3,:)=band(1:end-3,:) & band(2:end-2,:) & band(3:end-1,:) & band(4:end,:);
 end
 [~,row]=min(abs((1:2*w)'-(2*w+1-count))+2*p*(~band),[],1);
 j=strips(reshape(row,4*p,[])+(0:4*p-1)'*2*w);
 j=j+3*offset;stride=reshape(strips(2,:,:)-strips(1,:,:),[],1);
 for ch=1:3
  F(e,:,ch)=reshape(labkit.image.im2double(I(j)),p,[])';
  last(e,:,ch)=reshape(labkit.image.im2double(I(j+3*stride)),p,[])';
  adjacent=reshape(labkit.image.im2double(I(j+stride)),p,[])';
  if square||interior,innerRow(e,:,ch)=adjacent;end
  W(e,:,ch)=(adjacent+reshape(labkit.image.im2double(I(j+2*stride)),p,[])'+last(e,:,ch))/3;
  j=j+area;
 end
end
end
function [L,sizes,unanchored,joins,anchored,partner]=assemble(partner,margin,grid,A,B,shapes,border,candidates,cost,graph,rim,checkContacts,sumMargins)
if nargin<13,sumMargins=false;end
if nargin<12,checkContacts=false;end
if nargin<11,rim=[];end
anchored=false;
n=numel(partner)/4;
[label,xy,rot,joins,sizes,ids]=mergeGroups(partner,margin,shapes,candidates,cost,graph,~isempty(rim),checkContacts,sumMargins);
if size(shapes,1)>1
 main=xy(label==ids(1),:);span=sort(max(main,[],1)-min(main,[],1)+1);
 valid=find(all(shapes>=span,2));grid=shapes(valid(end),:);
end
L=zeros(grid);seed=[];
if ~isempty(rim) && numel(L)==n && sizes(1)>=4
 main=find(label==ids(1));
 [pos,keep,flatEdges]=jigsaw_auto.assembly.cornerAnchor(main,xy(main,:),rot(main),grid,rim,partner);
 if ~isempty(pos)
  seed=[4*(main(keep)-1)+rot(main(keep))+1 pos];
 end
 % Prefer independent perimeter evidence when the proposed frame has
 % at least as many boundary conflicts as agreements.
 if isempty(seed) || ~jigsaw_auto.assembly.borderAgreement(seed,grid,flatEdges)
  backup=seed;
  [partner,margin,seed,options]=jigsaw_auto.assembly.perimeterSeed(partner,margin,A,B,rim,grid);
  if ~isempty(seed)
   [label,xy,rot,joins,sizes,ids]=mergeGroups(partner,margin,sort(grid),candidates,cost,graph,true,checkContacts,sumMargins);
   main=find(label==ids(1));
   % Compare up to four corner chains by supported coverage before packing.
   % Use only the largest component so the extra work stays linear in its size
   % apart from sorting the transform votes.
   best=0;
   for k=1:numel(options)
    a=options{k};if isempty(a),continue,end
    tmp=L;tmp(a(:,2))=a(:,1);loc=zeros(n,1);loc(ceil(a(:,1)/4))=a(:,2);
    remaining=main(loc(main)==0);pos=[];
    if numel(remaining)>=2
     pos=jigsaw_auto.assembly.extendAnchor(remaining,xy,rot,tmp,loc,candidates);
    end
    score=size(a,1)+numel(pos);
    if score>best,best=score;seed=a;end
   end
   if isempty(flatEdges)
    flatEdges=false(size(rim));[~,ix]=mink(rim,2*sum(grid));flatEdges(ix)=true;
   end
  else
   seed=backup;
  end
 end
end
members=accumarray(label,(1:n)',[n 1],@(q){q},{[]});
% A stack of disjoint components never needs more than n slots.
stack=cell(n,1);top=numel(sizes);stack(1:top)=members(ids(top:-1:1));
filled=0;next=1;pending=0;firstPass=true;retry=true;
if ~isempty(seed)
 anchored=true;position=zeros(n,1);deferred=cell(n,1);
 L(seed(:,2))=seed(:,1);position(ceil(seed(:,1)/4))=seed(:,2);filled=size(seed,1);
end
while top>0 || pending>0
 if top==0
  % Complete supported gaps before arbitrary placements can influence them.
  [L,position,added]=jigsaw_auto.assembly.growGaps(L,position,candidates);
  filled=filled+added;
  stack(1:pending)=deferred(pending:-1:1);top=pending;
  % Newly anchored gaps can unlock a previously deferred group.
  % Give each group one more supported pass before arbitrary packing.
  pending=0;firstPass=retry;retry=false;
 end
 if filled>n/2 && numel(L)-filled<=128,break,end
 v=stack{top};top=top-1;placed=false;
 if ~isempty(seed)
  v=v(position(v)==0);
  if isempty(v),continue,end
 end
 pos=[];angle=0;
 if anchored && numel(v)>=2
  [pos,keep,angle]=jigsaw_auto.assembly.extendAnchor(v,xy,rot,L,position,candidates);
  if firstPass && isempty(pos) && numel(v)>=4
   [pos,keep,angle]=fitCorner(v,xy(v,:),rot(v),L,flatEdges,partner);
  end
 end
 if ~isempty(pos)
  position(v(keep))=pos;
  L(pos)=4*(v(keep)-1)+mod(rot(v(keep))+angle,4)+1;
  filled=filled+numel(pos);
  if any(~keep)
   top=top+1;stack{top}=v(~keep);
  end
  continue
 end
 % Arbitrary placements cannot vote or rule out a corner orientation.
 if anchored && firstPass
  pending=pending+1;deferred{pending}=v;continue
 end
 if isscalar(v)
  while L(next)~=0,next=next+1;end
  L(next)=4*(v-1)+rot(v)+1;filled=filled+1;continue
 end
 empty=find(L==0);
 for r=0:3
  z=rotate(xy(v,:),r);z=z-min(z);
  pos=jigsaw_auto.assembly.firstFit(L,empty,z);
  if ~isempty(pos)
   L(pos)=4*(v-1)+mod(rot(v)+r,4)+1;filled=filled+numel(v);placed=true;break
  end
 end
 if ~placed && anchored && numel(v)>=min(grid)
  [pos,keep,angle]=jigsaw_auto.assembly.partialFit(L,xy(v,:));
  if ~isempty(pos)
   L(pos)=4*(v(keep)-1)+mod(rot(v(keep))+angle,4)+1;
   filled=filled+numel(pos);
   if any(~keep)
    top=top+1;stack{top}=v(~keep);
   end
   continue
  end
 end
 if ~placed && graph && numel(v)>2
  % Split along a balanced cut and retry both halves before loose pieces.
  [~,axis]=max(max(xy(v,:))-min(xy(v,:)));
  q=xy(v,axis);cut=median(q);left=q<=cut;
  if all(left),left=q<cut;end
  stack{top+1}=v(~left);stack{top+2}=v(left);top=top+2;
 end
end
[L,unanchored]=jigsaw_auto.assembly.fillLayout(L,A,B,border);
end
function z=rotate(z,r)
for k=1:r,z=[-z(:,2) z(:,1)];end
end

function [pos,keep,angle]=fitCorner(v,z,r,L,rim,partner)
% Require exactly one non-overlapping rotation.
pos=[];keep=[];angle=0;
if nnz(rim(4*(v-1)+(1:4)))<4,return,end
grid=size(L);
for turn=0:3
 if turn>0,z=[-z(:,2) z(:,1)];end
 [cells,inside]=jigsaw_auto.assembly.cornerAnchor(v,z,mod(r+turn,4),grid,rim,partner);
 if isempty(cells)||any(L(cells)),continue,end
 if ~isempty(pos),pos=[];return,end
 pos=cells;keep=inside;angle=turn;
end
end

function [label,xy,rot,joins,sizes,ids]=mergeGroups(partner,margin,shapes,candidates,cost,graph,allowWeak,checkContacts,sumMargins)
% Merge mutually supported seams as rigid groups in descending confidence.
joins=0;n=numel(partner)/4;label=(1:n)';xy=zeros(n,2);rot=zeros(n,1);
step=[-1 0;0 1;1 0;0 -1];
% Filter reciprocal edges once and keep each component's members.
edge=(1:4*n)';strength=min(margin,margin(partner));
pairs=find(edge<partner & partner(partner)==edge & strength>=0);
priority=strength(pairs);
if sumMargins,priority=margin(pairs)+margin(partner(pairs));end
[~,order]=sort(priority,'descend');
pairs=pairs(order);strong=pairs(strength(pairs)>=.25*graph);
parts=num2cell((1:n)');
% A connected group of k pieces spans at most k cells on either axis.
limit=max(min(shapes,[],2));
stamp=zeros(max(prod(shapes,2)),1);
if checkContacts,owner=stamp;end
queue=strong;
for pass=1:2
 if pass==2
  if ~graph,break,end
  [label,xy,rot,joins]=jigsaw_auto.geometry.poseVotes(label,xy,rot,candidates,cost,margin,shapes);
  if ~allowWeak || numel(pairs)==numel(strong),break,end
  % Protect groups with at least as many internal strong links as pieces.
  x=label(ceil(strong/4));y=label(ceil(partner(strong)/4));
  locked=accumarray(x(x==y),ones(nnz(x==y),1),[n 1])>=accumarray(label,1,[n 1]);
  parts=accumarray(label,(1:n)',[n 1],@(q){q},{[]});
  queue=pairs(numel(strong)+1:end);
 end
 for edgeId=reshape(queue,1,[])
  a=edgeId;
  b=partner(a);i=ceil(a/4);j=ceil(b/4);
  if label(i)==label(j),continue,end
  u=parts{label(i)};v=parts{label(j)};
  if pass==2
   if locked(label(i)) || locked(label(j)) || min(numel(u),numel(v))>1,continue,end
   if numel(v)>1
    [a,b]=deal(b,a);[i,j]=deal(j,i);[u,v]=deal(v,u);
   end
  end
  d=mod(a-1-rot(i),4);r=mod(b-1-rot(j)-d-2,4);
  z=rotate(xy(v,:)-xy(j,:),r)+xy(i,:)+step(d+1,:);
  if numel(u)+numel(v)>2 || limit<2
   allxy=[xy(u,:);z];lo=min(allxy);span=max(allxy)-lo+1;
   if numel(u)+numel(v)>limit && ~any(all(shapes>=sort(span),2)),continue,end
   % Rigid motion preserves uniqueness within each group. Only cross-group
   % collisions are possible. Each candidate edge supplies a fresh stamp.
   key=allxy(:,1)-lo(1)+1+span(1)*(allxy(:,2)-lo(2));
   stamp(key(1:numel(u)))=a;
   if any(stamp(key(numel(u)+1:end))==a),continue,end
  end
  if checkContacts && pass==1 && numel(u)>1 && numel(v)>1
   % An additional contact between rigid groups must have some support
   % beyond the seed. Exclude wraparound at the bounding box edges.
   owner(key(1:numel(u)))=u;
   right=key(numel(u)+1:end);
   around=right+[-1 span(1) 1 -span(1)];
   valid=around>=1 & around<=prod(span);
   valid(:,1)=valid(:,1) & mod(right-1,span(1))~=0;
   valid(:,3)=valid(:,3) & mod(right,span(1))~=0;
   valid(valid)=stamp(around(valid))==a;
   if nnz(valid)>1
    [iv,dv]=find(valid);
    iu=owner(around(valid));iv=v(iv);dir=mod(dv+1,4);
    e=4*(iu-1)+1+mod(dir+rot(iu),4);
    f=4*(iv-1)+1+mod(dir+2+rot(iv)+r,4);
    hit=any(candidates(e,:)==f,2) | any(candidates(f,:)==e,2);
    if ~any(e~=a & hit),continue,end
   end
  end
  parts{label(i)}=[u;v];parts{label(j)}=[];
  xy(v,:)=z;rot(v)=mod(rot(v)+r,4);label(v)=label(i);
 end
end
[sizes,ids]=sort(accumarray(label,1,[n 1]),'descend');sizes=sizes(sizes>0);
end
