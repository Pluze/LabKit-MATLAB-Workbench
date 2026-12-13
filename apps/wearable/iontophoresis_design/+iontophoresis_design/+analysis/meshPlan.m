function plan=meshPlan(pads,p,thickness)
% Plan physical grid dimensions without allocating grid arrays.
if nargin<3, thickness=10; end % Study reconstruction depth in mm.
step=p.stepMM;
if ~isscalar(step) || ~isreal(step) || ~isfinite(step) || step<=0
    error("iontophoresis:Parameters","XY grid step must be positive and finite (mm).");
end
[x,y]=boundingbox([pads.shape]);
lo=[x(1) y(1)];
hi=[x(2) y(2)];
span=hi-lo;
if isfield(p,"conductivity")
    span=iontophoresis_design.analysis.meshCoordinate(span);
end
margin=max(span)/4;
if isfield(p,"conductivity")
    % The same baseline as the Cho comparison, measured from every pad edge.
    margin=max(margin,12);
end
if isfield(p,"minMarginMM"), margin=max(margin,p.minMarginMM); end
if isfield(p,"conductivity")
    % Keep a grid vertex at the center of the layout.
    halfCells=ceil((span/2+margin)/step);
    dims=2*halfCells;
    origin=(lo+hi)/2-halfCells*step;
else
    first=floor((lo-margin)/step);
    dims=ceil((hi+margin)/step)-first;
    origin=first*step;
end
counts=max(2,ceil(thickness/step));
n=prod(dims)*sum(counts);
[~,indexLimit]=computer;
if any(dims<2) || ~isfinite(n) || 7*n>indexLimit || any(abs(origin/step)>flintmax)
    error("iontophoresis:Resolution","Choose a step with at least two XY cells per side and a representable 3D sparse matrix.");
end
% Planning heuristics. ICT fill and PCG iterations vary with contact geometry.
% Measured reference: two rectangular pads, 313200 cells, 1.53 s conduction.
seconds=1.53*(n/313200)^(4/3);
if isfield(p,"gelThicknessMM")
    % Two transport scenarios and retained single-precision concentration frames.
    [timeSamples,rateIndex]=iontophoresis_design.analysis.sweatTimeGrid(p,p.collectionMin);
    seconds=seconds+8*(n/140000)*max(0.5,(0.5/step)^1.5)*numel(timeSamples)/160;
    rateSamples=numel(rateIndex);
    gib=(1632*n+8*rateSamples*prod(dims))/2^30;
else
    gib=1536*n/2^30;
end
% Two seven-entry sparse systems, ICT fill, vectors, field/transport temporaries.
minutes=max(1,seconds)/60;
description=compose("%d × %d × %d · %.3g M cells · ~%.2g GiB working memory · ~%.2g–%.2g min. Rough estimate; load, contact geometry and convergence affect cost.", ...
    dims(1),dims(2),sum(counts),n/1e6,gib,minutes/2,minutes*3);
if isfield(p,"conductivity")
    longest=sqrt(2*step^2+max(thickness./counts)^2);
    description=description+compose(" Longest tetrahedral edge %.3g mm.",longest);
end
plan=struct("dims",dims,"origin",origin,"counts",counts,"description",description, ...
    "warn",seconds>=120 || gib>=4);
end
