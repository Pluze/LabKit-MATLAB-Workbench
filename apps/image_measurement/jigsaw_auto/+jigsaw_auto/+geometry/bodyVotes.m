function [points,angles,strength] = bodyVotes(edges,model,pitch)
% Generalized Hough voting in the local camera metric. An unresolved
% tab cannot vote reliably. Use only the shoulders and accumulate the
% four outward directions separately before looking for a center.
dims = size(edges{1});
step = max(pitch/10,max(dims)/384);
grid = floor(dims/step)+2;
directions = 48;
difference = edges{1}-edges{2};
energy = hypot(difference,edges{3});
% Nonmaximum suppression in windows of roughly one optical sample.
samples = max(1,round(pitch/36));
peaks = energy==jigsaw_auto.pixels.expand(energy,ones(samples)) & energy>log1p(.25);
peaks([1 end],:) = false;
peaks(:,[1 end]) = false;
[y,x] = find(peaks);
normal = .5*atan2(double(edges{3}(peaks)),double(difference(peaks)));
weight = sqrt(double(energy(peaks)));
% Transform the measured gradient as a covector and the hypothesized
% normal and tangent as displacements back to sensor coordinates.
basis = [ones(numel(x),1) x/max(dims) y/max(dims)]*model;
nx = cos(normal).*basis(:,1)+sin(normal).*basis(:,2);
ny = cos(normal).*basis(:,3)+sin(normal).*basis(:,4);
phase = atan2(ny,nx);
u = cos(phase);
v = sin(phase);
normalX = u.*basis(:,1)+v.*basis(:,3);
normalY = u.*basis(:,2)+v.*basis(:,4);
alongX = u.*basis(:,3)-v.*basis(:,1);
alongY = u.*basis(:,4)-v.*basis(:,2);
votes = zeros(prod(grid)*directions,1);
for signum=[1 -1]
    turn = mod(round(phase*directions/(2*pi))+(signum<0)*directions/2,directions);
    for flank=[-.46 -.36 -.26 .26 .36 .46]
        col = 1+round((x+signum*normalX/2+flank*alongX)/step);
        row = 1+round((y+signum*normalY/2+flank*alongY)/step);
        ok = row>=1 & row<=grid(1) & col>=1 & col<=grid(2);
        index = row+(col-1)*grid(1)+turn*prod(grid);
        votes = votes+accumarray(index(ok),weight(ok),size(votes));
    end
end
% Pool each plane separately. Angles wrap, opposite sides of the
% photograph do not.
kernel = [1 4 6 4 1]/16;
field = reshape(votes,prod(grid),directions);
for k=1:directions
    plane = conv2(kernel,kernel,reshape(field(:,k),grid),'same');
    field(:,k) = plane(:);
end
field = conv2(field(:,[end-1 end 1:end 1 2]),kernel,'valid');
score = prod(reshape(field,prod(grid),directions/4,4),3).^.25;
[height,bin] = max(score,[],2);
height = reshape(height,grid);
keep = height>0 & height==jigsaw_auto.pixels.expand(height,ones(5));
[row,col] = find(keep);
strength = height(keep);
points = step*([col row]-1);
angles = (bin(keep)-1)*2*pi/directions;
end
