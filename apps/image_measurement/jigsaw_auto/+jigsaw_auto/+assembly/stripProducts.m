function cross = stripProducts(sides,flip)
% Sample depth runs along dimension two, oriented cuts along three.
[height,width,count] = size(sides);
% One cross product provides the correlations at every sample depth.
first = reshape(sides,height,[]);
second = reshape(sides(end:-1:1,:,flip),height,[]);
cross = reshape(first.'*second,width,count,width,count);
cross = reshape(permute(cross,[2 4 1 3]),count*count,width*width);
end
