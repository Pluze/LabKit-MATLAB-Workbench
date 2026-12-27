function image = levelPaper(image,turns)
% Use only the long axis of each strip. Level the exposed white paper
% without interpolating across a seam or altering the original result.
along = 1+mod(turns,2);
levels = sort(mean(image,3),along);
index = ceil(.9*size(image,along));
if along==1
    white = levels(index,:);
else
    white = levels(:,index);
end
reference = max(eps,median(white));
% Dark columns may be a printed rule. Limit any lift to one stop.
gain = reference./max(eps,max(reference/2,white));
image = min(1,image.*gain);
end
