function H=projectiveMap(from,to,~)
% Inverse homography from four corresponding corners.
p=[to ones(4,1)];
z=zeros(4,3);
a=[p z -to.*from(:,1);z p -to.*from(:,2)];
H=reshape([a\from(:);1],3,3)';
end
