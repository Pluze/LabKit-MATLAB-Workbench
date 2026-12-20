function y=singlePixels(a)
y=single(a);
if isinteger(a),y=y/single(intmax(class(a)));end
end
