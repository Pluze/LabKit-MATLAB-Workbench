function y=qtl(x,q)
% NumPy-style linear empirical quantile (not MATLAB midpoint convention).
x=sort(x(:));if isempty(x),y=NaN;return,end
i=1+(numel(x)-1)*q;l=floor(i);h=ceil(i);y=x(l)+(i-l).*(x(h)-x(l));
end
