function y=perimeter(a)
y=a & conv2(double(a),[0 1 0;1 1 1;0 1 0],'same')<5;
end
