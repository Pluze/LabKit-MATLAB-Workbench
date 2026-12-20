function [L,C,im,m,info]=closedLoop(L,base,f,t,arc,context,shape,frames,ds,rep,progress,advance,watch)
if nargin<13,watch=[];end
if nargin<12,advance=@(~)[];end
% Multi-hypothesis subpixel seams, region factors and joint camera/layout
% feedback. All measurements from observed pixels. No reference image.
n=numel(f);H=numel(frames);Q=zeros(n,n,H);Z=zeros(n,4,5,H);
for k=1:H
 advance(.78+.04*(k-1)/H);
 progress(sprintf('Continuous contour matching: hypothesis %d/%d',k,H));
 [q,T0,ok0,D0,P0]=jigsaw_auto.geometry.Registration.matrix(frames(k).mask,base,t,progress);Q(:,:,k)=q;Z(:,:,:,k)=jigsaw_auto.assembly.RegionLayout.features(frames(k).im,frames(k).mask);
 if k==1,T=T0;ok=ok0;D=D0;P=P0;end
end
q=median(Q,3);C=base+.26*q;Z=mean(Z,4);old=L;im=frames(1).im;m=frames(1).mask;
% Preserve global uniqueness via rigid block moves. Higher-order factors enter
% the annealing objective directly, rather than being a post-hoc diagnostic.
region=struct('Z',Z,'T',T,'ok',ok,'weight',.65);
advance(.82);progress('Joint four-piece region search');
[L,~]=jigsaw_auto.assembly.globalSearch(L,C,f,74,180000,progress,region,[],[],watch);
[L,itr]=jigsaw_auto.assembly.RegionLayout.optimize(L,C,f,Z,T,ok,2,.65);
progress('Learning the regional artwork prior from intact tile interiors');
model=jigsaw_auto.matching.ArtworkPrior.train(im,m);
candidateScores=jigsaw_auto.assembly.RegionLayout.scoreAll(L,C,f,Z,T,ok,model);best=L;bestScore=candidateScores;
% Each proposal is selected using the same independent learned regional prior;
% scene-specific truth is never used to choose the weighting or candidate.
region.weight=3;
 candidateScores(4)=0;
 seeds=[13 74];
 for run=1:2
  seed=seeds(run);
  [v,~]=jigsaw_auto.assembly.globalSearch(L,C,f,seed,300000,progress,region,@(x)advance(.83+.036*(run-1+x)),[],watch);
  e=jigsaw_auto.assembly.RegionLayout.scoreAll(v,C,f,Z,T,ok,model);candidateScores(run+1)=e;
  if e<bestScore,bestScore=e;best=v;end
 end
L=best;
region.model=model;
advance(.91);progress('Joint learned-region layout refinement');
[proposal,~]=jigsaw_auto.assembly.globalSearch(L,C,f,74,180000,progress,region,[],[],watch);
e=jigsaw_auto.assembly.RegionLayout.scoreAll(proposal,C,f,Z,T,ok,model);candidateScores(4)=e;if e<bestScore-.01*max(1,abs(bestScore)),L=proposal;end
% Alternating continuous and discrete optimization. A global contour bundle
% updates all tile poses and shared source-camera parameters.
advance(.92);initialImage=im;initialMask=m;[a,b,first]=jigsaw_auto.geometry.bundle(L,im,m,D,P,ds,rep,progress);
progress('Recomputing matching evidence after geometric correction');
[V,~,~,~]=jigsaw_auto.matching.match(a,b,'arc',@(x)advance(.93+.01*x));p=median(V(isfinite(V)));if isempty(p)||p<=eps,p=1;end;V=V/p;
C=C+.12*V;
[proposal,itr2]=jigsaw_auto.assembly.RegionLayout.optimize(L,C,f,jigsaw_auto.assembly.RegionLayout.features(a,b),T,ok,1,.65);
aScore=jigsaw_auto.assembly.RegionLayout.scoreAll(L,C,f,Z,T,ok,model);bScore=jigsaw_auto.assembly.RegionLayout.scoreAll(proposal,C,f,Z,T,ok,model);if bScore<aScore-.01*max(1,abs(aScore)),L=proposal;end
% Orientation evidence remains independent of the recently warped image. This
% avoids rewarding a wrong pose simply because its geometry was fitted to it.
% Revisit clusters of misplaced tiles using the remeasured seams.
% Keep the independent orientation check and compare joint scores after it.
progress('Rechecking local placement and orientation');
candidate=jigsaw_auto.assembly.LayoutSearch.lns(L,C,f,.5,600);
L=jigsaw_auto.geometry.poseRefine(L,base,arc,context,shape,f);
if ~isequal(ceil(candidate/4),ceil(L/4))
 candidate=jigsaw_auto.geometry.poseRefine(candidate,base,arc,context,shape,f);
 score=@(x)jigsaw_auto.assembly.RegionLayout.scoreAll(x,C,f,Z,T,ok,model);
 if score(candidate)<score(L),L=candidate;end
end
[~,~,~,edges]=jigsaw_auto.matching.match(initialImage,initialMask,'arc',[]);
[proposal,review]=jigsaw_auto.assembly.reviewPhoto(L,C,edges);
if review.accepted>0
 score=@(x)jigsaw_auto.assembly.RegionLayout.scoreAll(x,C,f,Z,T,ok,model);
 review.vetoed=score(proposal)>=score(L);
 if ~review.vetoed,L=proposal;end
end
[im,m,last]=jigsaw_auto.geometry.bundle(L,initialImage,initialMask,D,P,ds,rep,progress);
[regionMap,cycleMap]=jigsaw_auto.assembly.RegionLayout.factors(L,Z,T,ok);
info=struct('review',review,'initialLayout',old,'finalLayout',L,'registration',q,'relativeTransform',T,'registered',ok,'initialContours',{P},'region',regionMap,'cycle',cycleMap,'regionTrace',itr,'feedbackTrace',itr2,'firstBundle',first,'finalBundle',last,'learnedMap',jigsaw_auto.matching.ArtworkPrior.cost(L,model),'priorCalibration',[model.positive model.negative],'candidateScores',candidateScores,'occupancyBefore',jigsaw_auto.matching.contactArea(initialMask,L),'occupancyAfter',jigsaw_auto.matching.contactArea(m,L),'changedStates',nnz(old~=L));
end
