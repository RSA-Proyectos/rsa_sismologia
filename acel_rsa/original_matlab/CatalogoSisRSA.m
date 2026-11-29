function varargout = CatalogoSisRSA(varargin)
% CATALOGOSISRSA MATLAB code for CatalogoSisRSA.fig
%      CATALOGOSISRSA, by itself, creates a new CATALOGOSISRSA or raises the existing
%      singleton*.
%
%      H = CATALOGOSISRSA returns the handle to a new CATALOGOSISRSA or the handle to
%      the existing singleton*.
%
%      CATALOGOSISRSA('CALLBACK',hObject,eventData,handles,...) calls the local
%      function named CALLBACK in CATALOGOSISRSA.M with the given input arguments.
%
%      CATALOGOSISRSA('Property','Value',...) creates a new CATALOGOSISRSA or raises the
%      existing singleton*.  Starting from the left, property value pairs are
%      applied to the GUI before CatalogoSisRSA_OpeningFcn gets called.  An
%      unrecognized property name or invalid value makes property application
%      stop.  All inputs are passed to CatalogoSisRSA_OpeningFcn via varargin.
%
%      *See GUI Options on GUIDE's Tools menu.  Choose "GUI allows only one
%      instance to run (singleton)".
%
% See also: GUIDE, GUIDATA, GUIHANDLES

% Edit the above text to modify the response to help CatalogoSisRSA

% Last Modified by GUIDE v2.5 01-Jun-2020 13:45:12

% Begin initialization code - DO NOT EDIT
gui_Singleton = 1;
gui_State = struct('gui_Name',       mfilename, ...
                   'gui_Singleton',  gui_Singleton, ...
                   'gui_OpeningFcn', @CatalogoSisRSA_OpeningFcn, ...
                   'gui_OutputFcn',  @CatalogoSisRSA_OutputFcn, ...
                   'gui_LayoutFcn',  [] , ...
                   'gui_Callback',   []);
if nargin && ischar(varargin{1})
    gui_State.gui_Callback = str2func(varargin{1});
end

if nargout
    [varargout{1:nargout}] = gui_mainfcn(gui_State, varargin{:});
else
    gui_mainfcn(gui_State, varargin{:});
end
% End initialization code - DO NOT EDIT


% --- Executes just before CatalogoSisRSA is made visible.
function CatalogoSisRSA_OpeningFcn(hObject, eventdata, handles, varargin)
% This function has no output args, see OutputFcn.
% hObject    handle to figure
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)
% varargin   command line arguments to CatalogoSisRSA (see VARARGIN)

% Choose default command line output for CatalogoSisRSA
handles.output = hObject;

% Update handles structure
guidata(hObject, handles);

% UIWAIT makes CatalogoSisRSA wait for user response (see UIRESUME)
% uiwait(handles.figure1);
[file2,path2] = uigetfile('*.xlsx');
if file2==0
    msgbox('No seleccionó ningún archivo','Mensaje');
    close (gcbf);
  else
    filename2 = fullfile(path2,file2);
    %PROCESO DE ABIR ARCHIVO CON DATOS DEL CATÁLOGO SÍSMICO
    sheet = 'Catálogo-de-Eventos-Sísmicos';
    xlRange = ''; %'A2:T29783'
    %importando datos del catalogo
   [~, ~, raw] = xlsread(filename2,sheet,xlRange);
raw(cellfun(@(x) ~isempty(x) && isnumeric(x) && isnan(x),raw)) = {''};
stringVectors = string(raw(:,[17,18,19,20]));
stringVectors(ismissing(stringVectors)) = '';
raw = raw(:,[1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16]);

%% Replace non-numeric cells with NaN
R = cellfun(@(x) ~isnumeric(x) && ~islogical(x),raw); % Find non-numeric cells
raw(R) = {NaN}; % Replace non-numeric cells

%% Create output variable
data = reshape([raw{:}],size(raw));

%% Create table
InformacionSismicaRSA = table;

%% Allocate imported array to column variable names
InformacionSismicaRSA.ID = data(:,1);
InformacionSismicaRSA.ao = data(:,2);
InformacionSismicaRSA.mes = data(:,3);
InformacionSismicaRSA.dia = data(:,4);
InformacionSismicaRSA.hora = data(:,5);
InformacionSismicaRSA.min = data(:,6);
InformacionSismicaRSA.seg = data(:,7);
InformacionSismicaRSA.lat = data(:,8);
InformacionSismicaRSA.long = data(:,9);
InformacionSismicaRSA.prof = data(:,10);
InformacionSismicaRSA.rms = data(:,11);
InformacionSismicaRSA.ex = data(:,12);
InformacionSismicaRSA.ey = data(:,13);
InformacionSismicaRSA.eO = data(:,14);
InformacionSismicaRSA.ez = data(:,15);
InformacionSismicaRSA.Mag = data(:,16);
InformacionSismicaRSA.TipoMag = categorical(stringVectors(:,1));
InformacionSismicaRSA.Fuente = categorical(stringVectors(:,2));
InformacionSismicaRSA.Ruta = stringVectors(:,3);
InformacionSismicaRSA.Ubicacin = stringVectors(:,4);

set(handles.uitable1,'Data',data);
%% Clear temporary variables
clearvars data raw stringVectors R;
    
end


% --- Outputs from this function are returned to the command line.
function varargout = CatalogoSisRSA_OutputFcn(hObject, eventdata, handles) 
% varargout  cell array for returning output args (see VARARGOUT);
% hObject    handle to figure
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Get default command line output from handles structure
varargout{1} = handles.output;


% --- Executes on button press in pbAdd.
function pbAdd_Callback(hObject, eventdata, handles)
% hObject    handle to pbAdd (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)


% --- Executes on button press in pbEliminar.
function pbEliminar_Callback(hObject, eventdata, handles)
% hObject    handle to pbEliminar (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)


% --- Executes on button press in pbEditar.
function pbEditar_Callback(hObject, eventdata, handles)
% hObject    handle to pbEditar (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)


% --- Executes on button press in pbSalir.
function pbSalir_Callback(hObject, eventdata, handles)
close CatalogoSisRSA;
