function score=frameEnergy(L,D,flat)
score=0;
for k=0:3
 sides=4*floor((L-1)/4)+mod(L-1+k,4)+1;
 score=score+sum(flat(sides(1,:)));
 if k<2
  u=sides(2:end,:);v=sides(1:end-1,:);
  v=4*floor((v-1)/4)+mod(v+1,4)+1;
  score=score+sum(D(sub2ind(size(D),u(:),v(:))));
 end
 L=rot90(L);
end
end
