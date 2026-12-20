function [folded,columns]=hasUndercut(band,p)
% Columns run from exterior to interior. For fixed background area b,
% a single crossing minimizes the first moment at b*(b+1)/2.
% Each foreground/background inversion adds one pixel pair to the excess.
h=size(band,1);
core=reshape(band,h,p,[]);
background=double(~core(:,p/4+1:3*p/4,:));
background=reshape(background,h,[]);
b=sum(background,1);
excess=(1:h)*background-b.*(b+1)/2;
% A single inverted pair may be a one-pixel sampling error.
columns=reshape(excess>1,p/2,[])';
folded=any(columns,2);
end
