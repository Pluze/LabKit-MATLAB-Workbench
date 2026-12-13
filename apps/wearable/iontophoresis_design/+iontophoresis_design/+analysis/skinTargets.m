function targets = skinTargets()
% Anatomical dimensions in mm and isotropic DC conductivities in S/m.
% Sun 2017, Table 1; Song et al. 2023, Table 1 (skin conductivities);
% Scientific Reports 2025, doi:10.1038/s41598-025-26070-5, Table 1.
layers=["Stratum corneum","Viable epidermis","Dermis","Subcutis","Fat","Muscle"];
thickness=[0.014 0.300 2.200 3 3 5];
sigma=[2e-6 0.026 0.222 0.08 0.025 0.5];
titles=["Three-layer skin","Homogeneous skin","Skin and subcutis","Skin through muscle"];
counts=[3 3 4 6];
for k=numel(titles):-1:1
    idx=1:counts(k);
    targets(k)=struct("title",titles(k),"layers",layers(idx),"thickness",thickness(idx), ...
        "sigma",sigma(idx),"uniform",k==2);
end
end
