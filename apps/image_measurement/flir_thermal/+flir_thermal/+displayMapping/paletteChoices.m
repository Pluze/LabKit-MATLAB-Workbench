function choices = paletteChoices()
%PALETTECHOICES Return the display palettes available on the current target.
if exist("parula", "file") == 2
    choices = ["turbo", "iron", "hot", "parula", "gray"];
else
    choices = ["turbo", "iron", "hot", "gray"];
end
end
