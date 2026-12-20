function R=explore(path,I,progress,advance,live)
% Compare re-solved hypotheses using perimeter and seam residuals.
models=4;
R=[];scores=inf(1,models);counts=zeros(1,models);alts=cell(1,models);
for j=1:models
 if j==models && any(isfinite(scores) & arrayfun(@jigsaw_auto.assembly.compactGrid,counts))
  break
 end
 advance((j-1)/models);progress(sprintf('Evaluating segmentation %d of %d',j,models));
 mask=jigsaw_auto.sourceFiles.tableMask(I,j-1);
 if j==1,original=mask;elseif isequal(mask,original),continue,end
 S=jigsaw_auto.assembly.largeSheet(path,progress,@(x)advance((j-1+x)/models),live,[],[],'auto',false,struct('mask',mask));
 if isempty(S),continue,end
 if ~isfield(S,'residual'),if j==1,R=S;return,end;continue,end
 scores(j)=S.residual;counts(j)=size(S.centers,1);alts{j}=S;
end
if ~any(counts),return,end
scores=scores+2*(1-counts/max(counts));
[~,k]=min(scores);
% Nonfinite residuals denote incomplete boards. Retain the most evidence.
if ~isfinite(scores(k)),[~,k]=max(counts);end
R=alts{k};R.hypothesis=k;R.candidateScores=scores;R.candidateCounts=counts;
end
