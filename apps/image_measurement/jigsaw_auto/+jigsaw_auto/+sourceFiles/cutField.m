function [score,scale] = cutField(rgb)
% Recover the support behind many loose cutouts. Coarse
% illumination starts at the rim, then follows local changes in the
% exposed background. A strip can interrupt the fit along an entire row.
[h,w] = size(rgb,[1 2]);
step = max(1,ceil(max(h,w)/480));
probe = single(rgb(1:step:end,1:step:end,:));
[rows,cols] = size(probe,[1 2]);
rim = false(rows,cols);
rim([1 2 end-1 end],:) = true;
rim(:,[1 2 end-1 end]) = true;
[x,y] = meshgrid(linspace(-.5,.5,cols),linspace(-.5,.5,rows));
model = [ones(numel(x),1) x(:) y(:)];
observed = reshape(double(probe),[],3);
plane = model(rim(:),:)\observed(rim(:),:);
background = single(reshape(model*plane,rows,cols,3));
grain = max(abs(probe-movmean(movmean(probe,5,1),5,2)),[],3);
noise = max(9,2.5*median(grain(rim)));
radius = round(min(rows,cols)/9);
for pass=1:6
    % Large initial uncertainty allows a highlight to move into the
    % background estimate before deciding which pixels are opaque.
    deviation = max(abs(probe-background),[],3);
    keep = 1./(1+(deviation/(noise+max(0,3-pass)*12)).^4);
    keep(rim) = 1;
    span = 2*radius+1;
    average = @(x) movmean(movmean(x,span,1),span,2);
    mass = max(.08,average(keep));
    background = background+average((probe-background).*keep)./mass;
    radius = max(5,round(radius*.63));
end
% Compare chromaticity separately from the scalar change due to shadow.
col = min(cols,1+(0:w-1)/step);
row = min(rows,1+(0:h-1).'/step);
field = zeros(h,w,3,'single');
for k=1:3
    field(:,:,k) = interp2(background(:,:,k),col,row,'linear');
end
delta = single(rgb)-field;
scale = sum(delta.*field,3)./max(1,sum(field.^2,3));
residual = delta-min(.01,max(-.25,scale)).*field;
tone = mean(residual,3);
chroma = max(abs(residual-tone),[],3);
% Require both the sensor floor and the observed variation of the desk.
edge = [1:12 h-11:h];
grayNoise = max(5,jigsaw_auto.assembly.qtl(abs(tone(edge,:)),.98));
colorNoise = max(5,jigsaw_auto.assembly.qtl(chroma(edge,:),.98));
score = jigsaw_auto.pixels.box(max(abs(tone)/grayNoise,chroma/colorNoise),3);
end
