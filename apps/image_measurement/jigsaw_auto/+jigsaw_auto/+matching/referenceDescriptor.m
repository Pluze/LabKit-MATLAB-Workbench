function d=referenceDescriptor(a)
% Remove common-mode glare, then normalize exposure across the patch.
a=reshape(mean(mean(reshape(labkit.image.im2double(a),2,6,2,6,3),1),3),[],3);l=mean(a,2);ch=a-l;
d=[ch .25*(l-mean(l))];d=d(:)'/max(norm(d(:)),eps);
end
