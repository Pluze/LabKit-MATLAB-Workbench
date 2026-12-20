function ok=borderAgreement(seed,grid,on)
[y,x]=ind2sub(grid,seed(:,2));
outer=[y==1 x==grid(2) y==grid(1) x==1];
u=seed(:,1);flat=on(u-mod(u-1,4)+mod(u-1+(0:3),4));
ok=nnz(flat & outer)>nnz(xor(flat,outer));
end
