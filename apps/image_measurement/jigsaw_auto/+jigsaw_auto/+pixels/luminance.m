function g=luminance(a)
% MATLAB RGB to YIQ luminance row.
g=cast(.298936021293776*double(a(:,:,1))+.587043074451121*double(a(:,:,2))+.114020904255103*double(a(:,:,3)),'like',a);
end
