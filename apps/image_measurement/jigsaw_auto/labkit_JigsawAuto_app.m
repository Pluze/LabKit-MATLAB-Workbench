function varargout=labkit_JigsawAuto_app(varargin)
% Assemble photographed puzzle pieces and explore the matching evidence.
[varargout{1:nargout}]=jigsaw_auto.definition().launch(varargin{:});
end
