function [L,C,confidence]=photoLayout(med,trim,arc,context,shape,f,t,progress,advance,watch)
if nargin<10,watch=[];end
% Rank whole layouts under the same objective, regardless of proposal source.
[D,confidence]=jigsaw_auto.matching.seamConsensus(trim,arc,context,shape,f);
D=D*(median(trim(isfinite(trim)))/max(eps,median(D(isfinite(D)))));
% Keep sharp seams; ambiguous choices rely more on complementary channels.
weight=1-(confidence+confidence')/2;
C=trim+weight.*(D-trim);C(~isfinite(trim))=inf;
grids=jigsaw_auto.assembly.LayoutSearch.grids(numel(f)/4,f);
limit=grids(grids(:,1)<=grids(1,1)+.12*sqrt(2*sum(grids(1,2:3))),:);
if size(limit,1)>1&&grids(1,2)<max(grids(:,2))
 % Compare plausible dimensions with a cheap preliminary beam.
 [probe,~]=jigsaw_auto.assembly.LayoutSearch.full(C,f,.5,1000,3,limit);
 if ~isempty(probe),limit=[0 size(probe)];end
else
 limit=max(1,nnz(grids(:,1)<=grids(1,1)+.5));
end
costs={C,trim,med,C+.09*jigsaw_auto.assembly.cycleSupport(C,f,t)};
starts=cell(1,numel(costs));best=inf;L=[];
for j=1:numel(costs)
 advance(.38+.3*(j-1)/numel(costs));
 progress(sprintf('Global layout %d/%d',j,numel(costs)));
 V=costs{j};
 a=jigsaw_auto.assembly.LayoutSearch.full(V,f,.5,3500,3,limit);
 if isempty(a),continue,end
 a=jigsaw_auto.assembly.LayoutSearch.lns(a,V,f,.5,120);
 if any(cellfun(@(x)isequal(x,a),starts)),continue,end
 starts{j}=a;
 [q,e]=jigsaw_auto.assembly.globalSearch(a,C,f,13,120000,progress,[],[],[],watch);
 if e<best,best=e;L=q;end
end
if isempty(L),error('No full rectangular candidate.');end
advance(.69);
% Nonadjacent positions are conditionally independent. Exact assignment
% can move any number of pieces simultaneously without breaking uniqueness.
L=jigsaw_auto.assembly.reassign(L,C,f);
L=jigsaw_auto.assembly.LayoutSearch.lns(L,C,f,.5,300);
L=jigsaw_auto.assembly.reassign(L,C,f);
end
