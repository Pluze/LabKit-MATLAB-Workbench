function r=interiorLoss(D,x,y)
% Compare both inward bands, reversing only the tangential direction.
v=abs(D(x(:),:,:)-D(y(:),[4:-1:1 8:-1:5 12:-1:9],:));
r=reshape(mean(v,2,'omitnan'),[size(x),2]);
end
