function varargout = labkit_Raman_app(varargin)
%LABKIT_RAMAN_APP Open Raman for spectrum comparison and peak measurement.
    [varargout{1:nargout}] = raman.definition().launch(varargin{:});
end
