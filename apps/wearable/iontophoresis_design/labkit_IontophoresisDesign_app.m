function varargout = labkit_IontophoresisDesign_app(varargin)
%LABKIT_IONTOPHORESISDESIGN_APP Compare DXF electrode layouts for iontophoresis.
%   Open the App, draw or import planar footprints, assign terminals, set the drive current or
%   mean anode current density and exposure time, and choose Run 3D solve.
    [varargout{1:nargout}] = iontophoresis_design.definition().launch(varargin{:});
end
