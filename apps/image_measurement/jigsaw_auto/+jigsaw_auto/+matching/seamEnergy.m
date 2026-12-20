function score=seamEnergy(L,A,B)
% Symmetric squared residual over physical contacts, with no wraparound.
score=0;
for d=0:1
 a=L(2:end,:);b=L(1:end-1,:);ok=a>0 & b>0;
 a=a(ok);b=b(ok);
 u=a-mod(a-1,4)+mod(a-1+d,4);
 v=b-mod(b-1,4)+mod(b+1+d,4);
 score=score+sum((A(u,:)-B(v,:)).^2,'all');
 L=rot90(L);
end
end
