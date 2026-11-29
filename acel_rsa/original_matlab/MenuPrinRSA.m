function varargout = MenuPrinRSA(varargin)
% MENUPRINRSA MATLAB code for MenuPrinRSA.fig
%      MENUPRINRSA, by itself, creates a new MENUPRINRSA or raises the existing
%      singleton*.
%
%      H = MENUPRINRSA returns the handle to a new MENUPRINRSA or the handle to
%      the existing singleton*.
%
%      MENUPRINRSA('CALLBACK',hObject,eventData,handles,...) calls the local
%      function named CALLBACK in MENUPRINRSA.M with the given input arguments.
%
%      MENUPRINRSA('Property','Value',...) creates a new MENUPRINRSA or raises the
%      existing singleton*.  Starting from the left, property value pairs are
%      applied to the GUI before MenuPrinRSA_OpeningFcn gets called.  An
%      unrecognized property name or invalid value makes property application
%      stop.  All inputs are passed to MenuPrinRSA_OpeningFcn via varargin.
%
%      *See GUI Options on GUIDE's Tools menu.  Choose "GUI allows only one
%      instance to run (singleton)".
%
% See also: GUIDE, GUIDATA, GUIHANDLES

% Edit the above text to modify the response to help MenuPrinRSA

% Last Modified by GUIDE v2.5 15-Oct-2021 17:26:24

% Begin initialization code - DO NOT EDIT
global rutas dirtra
dirtra = 'D:\Dia\Acel-RSA';
rutas = path;
%userpath(dirtra)
path(rutas,dirtra)

gui_Singleton = 1;
gui_State = struct('gui_Name',       mfilename, ...
                   'gui_Singleton',  gui_Singleton, ...
                   'gui_OpeningFcn', @MenuPrinRSA_OpeningFcn, ...
                   'gui_OutputFcn',  @MenuPrinRSA_OutputFcn, ...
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


% --- Executes just before MenuPrinRSA is made visible.
function MenuPrinRSA_OpeningFcn(hObject, eventdata, handles, varargin)

% This function has no output args, see OutputFcn.
% hObject    handle to figure
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)
% varargin   command line arguments to MenuPrinRSA (see VARARGIN)
% Choose default command line output for MenuPrinRSA
handles.output = hObject;
% Update handles structure
guidata(hObject, handles);
% UIWAIT makes MenuPrinRSA wait for user response (see UIRESUME)
% uiwait(handles.figure1);


% --- Outputs from this function are returned to the command line.
function varargout = MenuPrinRSA_OutputFcn(hObject, eventdata, handles) 
% varargout  cell array for returning output args (see VARARGOUT);
% hObject    handle to figure
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Get default command line output from handles structure
varargout{1} = handles.output;


% --------------------------------------------------------------------
function Acelprin_Callback(hObject, eventdata, handles)



% --------------------------------------------------------------------
function abrirevt_Callback(hObject, eventdata, handles)
global datsisenc rutas dirtra
AcelRSA();


% --------------------------------------------------------------------
function inforsa_Callback(hObject, eventdata, handles)



% --------------------------------------------------------------------
function catsis_Callback(hObject, eventdata, handles)



% --------------------------------------------------------------------
function catacel_Callback(hObject, eventdata, handles)



% --------------------------------------------------------------------
function estacel_Callback(hObject, eventdata, handles)


% --------------------------------------------------------------------
function estsis_Callback(hObject, eventdata, handles)



% --------------------------------------------------------------------
function abrirtxt_Callback(hObject, eventdata, handles)
AbrirAcel();
uiwait;

% --------------------------------------------------------------------
function repaceleve_Callback(hObject, eventdata, handles)
GrafAcelFil();
uiwait;
% --------------------------------------------------------------------
function replistacel_Callback(hObject, eventdata, handles)
ReporteListaEvt();
uiwait;
% --------------------------------------------------------------------
function salir_Callback(hObject, eventdata, handles)
close (gcbf);
