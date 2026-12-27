function present = hasMat(image)
% A coloured mat may occupy only the inside of the photograph. Check
% for a coherent colour cast or a frame which differs from the interior.
[h,w] = size(image,[1 2]);
present = false;
if min(h,w)<96
    return
end
step = ceil(max(h,w)/96);
probe = single(image(1:step:end,1:step:end,:));
center = median(reshape(probe,[],3),1);
rows = reshape(image([1 end],1:step:end,:),[],3);
cols = reshape(image(1:step:end,[1 end],:),[],3);
% Include an occluded rim even if the mat itself is neutral. A third
% of an edge more than a third of the byte range away from the median
% is evidence of the surrounding hardware or an exposed scanner bed.
foreign = max(abs(single([rows;cols])-center),[],2)>255/3;
% On dark grain, the 30 percent shadow interval cannot resolve two
% 12-level noise bands. Retain the full covariance measurement there.
resolvable = .30*mean(center)>=2*12;
% Require at least the same chromatic separation as a foreign rim.
% A moderate cast occurs even on textured wood under a warm lamp.
colored = max(center)-min(center)>=255/3;
present = (colored && resolvable) || nnz(foreign)>min(size(probe,[1 2]))/3;
end
