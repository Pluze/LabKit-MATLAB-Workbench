function ok=predictableStrip(L)
% Compare a one-step linear forecast with the nearest observed sample.
% Use both tangent directions so reversing the seam preserves the decision.
ok=forecast(L);
% The tab can cross a sampling line several times. Treat the two
% shoulders as separate strips so no forecast spans the missing middle.
q=floor(size(L,2)/4);
if ~ok && q>=4
 ok=forecast([L(:,1:q);L(:,end-q+1:end)]);
end
end

function ok=forecast(L)
ok=false;
if size(L,2)<4 || isempty(L),return,end
L=[L;fliplr(L)];
step=L(:,4:end)-L(:,3:end-1);
slope=(L(:,3:end-1)-L(:,1:end-3))/2;
ok=median(abs(step(:)-slope(:)))<median(abs(step(:)));
end
