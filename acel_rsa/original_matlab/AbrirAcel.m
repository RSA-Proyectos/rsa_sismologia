function varargout = AbrirAcel(varargin)
% ABRIRACEL MATLAB code for AbrirAcel.fig
%      ABRIRACEL, by itself, creates a new ABRIRACEL or raises the existing
%      singleton*.
%
%      H = ABRIRACEL returns the handle to a new ABRIRACEL or the handle to
%      the existing singleton*.
%
%      ABRIRACEL('CALLBACK',hObject,eventData,handles,...) calls the local
%      function named CALLBACK in ABRIRACEL.M with the given input arguments.
%
%      ABRIRACEL('Property','Value',...) creates a new ABRIRACEL or raises the
%      existing singleton*.  Starting from the left, property value pairs are
%      applied to the GUI before AbrirAcel_OpeningFcn gets called.  An
%      unrecognized property name or invalid value makes property application
%      stop.  All inputs are passed to AbrirAcel_OpeningFcn via varargin.
%
%      *See GUI Options on GUIDE's Tools menu.  Choose "GUI allows only one
%      instance to run (singleton)".
%
% See also: GUIDE, GUIDATA, GUIHANDLES

% Edit the above text to modify the response to help AbrirAcel

% Last Modified by GUIDE v2.5 19-May-2020 11:11:41

% Begin initialization code - DO NOT EDIT
gui_Singleton = 1;
gui_State = struct('gui_Name',       mfilename, ...
                   'gui_Singleton',  gui_Singleton, ...
                   'gui_OpeningFcn', @AbrirAcel_OpeningFcn, ...
                   'gui_OutputFcn',  @AbrirAcel_OutputFcn, ...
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


%% --- Executes just before AbrirAcel is made visible.
function AbrirAcel_OpeningFcn(hObject, eventdata, handles, varargin)
global InformacionSismicaRSAS1 filename2 dirtra fechorarchivo Y1 datsisenc path1 file1
persistent lastPath

% This function has no output args, see OutputFcn.
% hObject    handle to figure
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)
% varargin   command line arguments to AbrirAcel (see VARARGIN)
% Choose default command line output for AbrirAcel
handles.output = hObject;
% Update handles structure
guidata(hObject, handles);
%Proceso para grbar última carpeta y abrir archivo
if isempty(lastPath) 
    lastPath = 0;
end    
if lastPath == 0
  [file1,path1] = uigetfile('*.*');
else
  [file1,path1] = uigetfile([lastPath '*.*']);
end
if path1 ~= 0
    lastPath = path1;
end

datsisenc{1,19}=[path1 file1];

 if file1==0 
    msgbox('No ha ingresado el archivo, intente nuevamente','ERROR');
    close(gcbf);
 else
    x = dir(fullfile(file1));%obtiene el path del archivo
    set(handles.editNomArc,'string',file1);  %Muestra nombre
    textofh=strsplit(x.date,' ');  %Lee fecha y hora de creación del archivo
    %Asigno datos de fecha y hora a cada variable
    fecha=char(textofh(1));
    hora=char(textofh(2));
    diaevento=fecha(1:2);
    mesevento=fecha(end-8:6);
    anioevento=fecha(end-3:end);
    horareg=hora(1:2);
    minureg=hora(4:5);
    segureg=hora(7:8);
    switch (mesevento)
    case 'ene'
       mesevento2d='01';
    case 'feb'
       mesevento2d='02';
    case 'mar'
       mesevento2d='03';
    case 'abr'
       mesevento2d='04';
    case 'may'
       mesevento2d='05';
    case 'jun'
       mesevento2d='06';
    case 'jul'
       mesevento2d='07';
    case 'ago'
       mesevento2d='08';
    case 'sep'
       mesevento2d='09';
    case 'oct'
       mesevento2d='10';
    case 'nov'
       mesevento2d='11';
    case 'dic'
       mesevento2d='12';
    otherwise
       disp(['mes mal ingresado', mesevento]) 
    end
    %Genero Nuevo Nombre de archivo en funcion de fecha de creación del archivo
    %Para buscar en el catálogo sísmico
    fechorarchivo=[anioevento,mesevento2d,diaevento,horareg,minureg,'00'];
    % Se muestra fecha y hora de archivo
    set(handles.textanio,'string',anioevento);
    set(handles.textmes,'string',mesevento2d);
    set(handles.textdia,'string',diaevento);
    set(handles.texthora,'string',horareg);
    set(handles.textminu,'string',minureg);
    contenidoarc=load(file1);
    Y1=contenidoarc;
    numlineas=length(contenidoarc);
    set(handles.ultimalinea,'string',numlineas);
    set(handles.conarc,'string',contenidoarc);
        datsisenc{1,1}=fechorarchivo;%indice
        datsisenc{1,2}=anioevento;%año
        datsisenc{1,3}=mesevento2d;%mes
        datsisenc{1,4}=diaevento;%dia
        datsisenc{1,5}=horareg;%hora
        datsisenc{1,6}=minureg;%min
        datsisenc{1,7}='00';%seg
        datsisenc{1,8}='-2.9000';%Lat.
        datsisenc{1,9}='-79.000';%Long.
        datsisenc{1,10}='1'
        datsisenc{1,11}='0.0';%Magn.
        datsisenc{1,12}='Sin Mg';%Unid Magn.
        datsisenc{1,13}='Equipo';%Fuente
        datsisenc{1,14}='Desconocido';%Ubicacion
    
    %cargo lista de estaciones.
    file2='Informacion-Sismica-RSA.xlsx';
    filename2=fullfile(dirtra,file2);
    %Importar datos de base de datos Archivo EXCEL - ESTACIONES
    [~, ~, InformacionSismicaRSAS1] = xlsread(filename2,'Estaciones-Acelerográficas','A2:L50');
    InformacionSismicaRSAS1(cellfun(@(x) ~isempty(x) && isnumeric(x) && isnan(x),InformacionSismicaRSAS1)) = {''};
    idx = cellfun(@ischar, InformacionSismicaRSAS1);
    InformacionSismicaRSAS1(idx) = cellfun(@(x) string(x), InformacionSismicaRSAS1(idx), 'UniformOutput', false);
    listaestaciones=InformacionSismicaRSAS1(:,2);
    set(handles.popnomest00,'string',listaestaciones);
    set(handles.popnomest,'string',listaestaciones);
    set(handles.popnomest00,'enable','on');
    % Clear temporary variables
    %clearvars idx;
 end 
 
    
    


% --- Outputs from this function are returned to the command line.
function varargout = AbrirAcel_OutputFcn(hObject, eventdata, handles) 
% varargout  cell array for returning output args (see VARARGOUT);
% hObject    handle to figure
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Get default command line output from handles structure

%varargout{1} = handles.output;
vanio = get(handles.textanio,'string');
vmes = get(handles.textmes,'string');
vdia = get(handles.textdia,'string');
vhor = get(handles.texthora,'string');
vmin = get(handles.textminu,'string');
nuevonom = sprintf('%02d%02d%02d%02d',vmes,vdia,vhor,vmin);
varargout{1} = nuevonom;
varargout{2} = vanio;
listaunidades = get(handles.uniace,'String');
pos1 = get(handles.uniace,'Value');
varargout{3} = listaunidades(pos1);
varargout{4} = get(handles.text03,'string');

function anio_Callback(hObject, eventdata, handles)

function text02_CreateFcn(hObject, eventdata, handles)

if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end

function mes_Callback(hObject, eventdata, handles)

function mes_CreateFcn(hObject, eventdata, handles)

if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end

function dia_Callback(hObject, eventdata, handles)

function dia_CreateFcn(hObject, eventdata, handles)

if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end

function horas_Callback(hObject, eventdata, handles)

function horas_CreateFcn(hObject, eventdata, handles)

if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end

function minutos_Callback(hObject, eventdata, handles)

function minutos_CreateFcn(hObject, eventdata, handles)

if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end

   
% --- Executes on button press in pbAbrirAcel.
function pbAbrirAcel_Callback(hObject, eventdata, handles)
global datsisenc Y1 dirtra fechorarchivo path1 file1 datevesis
cdde=get(handles.pumEventos,'Enable');
pathyfile=[path1 file1];
[path2,name1,ext1] = fileparts(pathyfile);
dirtra=path1;
if cdde=="off" % para abrir archivos txt, sin datos de fecha y hora
  datevesis = char(name1); 
 else    
  %%Lectura de datos en formato texto y pasa a numérico
  v1t=str2double(datsisenc(1,1));%indice
  v2t=str2double(datsisenc(1,2));%año
  v3t=str2double(datsisenc(1,3));%mes
  v4t=str2double(datsisenc(1,4));%dia
  v5t=str2double(datsisenc(1,5));%hora
  v6t=str2double(datsisenc(1,6));%min
  v7=str2double(datsisenc(1,7));%seg
  v8=str2double(datsisenc(1,8));%Lat.
  v9=str2double(datsisenc(1,9));%Long.
  v10=str2double(datsisenc(1,10));%Prof.
  v11=str2double(datsisenc(1,11));%Magn.
  v12=datsisenc(1,12);%Unid Magn.
  v13=datsisenc(1,13);%Fuente
  v14=datsisenc(1,14);%Ubicacion
  %Se pasa los datos a formato entero para algunos números
  v1=uint32(v1t);%indice
  v2=uint16(v2t);%año
  v3=uint16(v3t);%mes
  v4=uint16(v4t);%dia
  v5=uint16(v5t);%hora
  v6=uint16(v6t);%min
  fechasismo = sprintf('%4d/%02d/%02d',v2,v3,v4);
  fechahora = sprintf('%4d%02d%02d%02d%02d00',v2,v3,v4,v5,v6); 
  horsis = sprintf('%02d:%02d:%05.2f',v5,v6,v7);
  listaeventos=get(handles.pumEventos,'string');
  pos1=get(handles.pumEventos,'Value');
  datevesis = char(fechahora); 
end
listaestaciones=get(handles.popnomest00,'string');
valescogido=get(handles.popnomest00,'value');
newnomest=char(listaestaciones(valescogido));
newlatest=char(get(handles.latest,'string'));%Latitud de estación
newlonest=char(get(handles.lonest,'string'));%Longitud de estación
newaltest=char(get(handles.altest,'string'));% Altura sobre el nivel del mar de estación
%Completo datos en arreglo para pasar a otro bloque.
datsisenc{1,15}=newnomest;%Nombre de estación
datsisenc{1,16}=newlatest;%Latitud de estación
datsisenc{1,17}=newlonest;%Longitud de estación
datsisenc{1,18}=newaltest;% Altura sobre el nivel del mar de estación
datsisenc{1,19}=pathyfile;%Direccion y Nombre de archivo a GENERAR
prilinarc=num2str(1);
ultlinarc=num2str(length(Y1));
%ultlinarc=char(get(handles.ultimalinea,'string'));
MPS=char(get(handles.mueporseg,'string'));
lisuniace=get(handles.uniace,'string');
valuniace=get(handles.uniace,'value');
unideace=char(lisuniace(valuniace));
facescace=get(handles.escace,'string'); 
datsisenc{1,20}=prilinarc;%Primera linea de archivo a leer
datsisenc{1,21}=ultlinarc;%Última línea de archivo a leer
datsisenc{1,22}=MPS; %Nro de Muestras por segundo
datsisenc{1,23}=unideace; %Unidad en que está la aceleración
datsisenc{1,24}=facescace;%Factor a escalar el acelerograma
numserie=get(handles.text37,'string');  %numero de serie del equipo
datsisenc{1,25}=numserie;%Número de serie del equipo
%listacanal=get(handles.popupmenu5,'string');
%poscanal1=get(handles.popupmenu5,'Value');
%poscanal2=get(handles.popupmenu6,'Value');
%poscanal3=get(handles.popupmenu7,'Value');
IDEst=char(get(handles.text37,'string'));
%componente{1}=char(listacanal(poscanal1));
%componente{2}=char(listacanal(poscanal2));
%componente{3}=char(listacanal(poscanal3));
amortigua='5.0';
corrfil='Sin Corrección y Sin Filtro';
datsisenc{1,26}='Long';%Componente cana1-1
datsisenc{1,27}='Tran';%Componente cana1-2
datsisenc{1,28}='Vert';%Componente cana1-3
datsisenc{1,29}=amortigua;%Amortiguamiento del sistema para espectro, default 5%
datsisenc{1,30}=corrfil;%Corrección y/o filtro de la señal
datsisenc{1,32}=IDEst;%ID de la Estación
GrafAcelFil(datevesis);

command = ['CD ' dirtra];
status = system(command);
set(handles.pumEventos,'String','Eventos Encontrados');
set(handles.text37,'string','S/N');  %Numero de Serie de Equipo
set(handles.mueporseg,'String','S/V');  %Numero de Muestras por segundo
set(handles.text03,'String','---');  %Fecha y Hora a Buscar Encero
set(handles.editNomArc,'String','ASIGNE NUEVO ARCHIVO');  %Fecha Hora archivo Limpio
clear;
close (gcbf);




function InfoArch_Callback(hObject, eventdata, handles)
% hObject    handle to InfoArch (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of InfoArch as text
%        str2double(get(hObject,'String')) returns contents of InfoArch as a double






% --- Executes on selection change in text02.
function pmunidades_Callback(hObject, eventdata, handles)
% hObject    handle to text02 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: contents = cellstr(get(hObject,'String')) returns text02 contents as cell array
%        contents{get(hObject,'Value')} returns selected item from text02


% --- Executes during object creation, after setting all properties.
function pmunidades_CreateFcn(hObject, eventdata, handles)
% hObject    handle to text02 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: popupmenu controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end

% --- Executes on button press in pbcancel.
function pbcancel_Callback(hObject, eventdata, handles)
% hObject    handle to pbcancel (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)
close (gcbf);

function anio_CreateFcn(hObject, eventdata, handles)
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end

function edit7_Callback(hObject, eventdata, handles)
function edit7_CreateFcn(hObject, eventdata, handles)
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end
function edit8_Callback(hObject, eventdata, handles)
function edit8_CreateFcn(hObject, eventdata, handles)
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end
function edit9_Callback(hObject, eventdata, handles)
function edit9_CreateFcn(hObject, eventdata, handles)
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end
function edit10_Callback(hObject, eventdata, handles)
function edit10_CreateFcn(hObject, eventdata, handles)
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end
function edit11_Callback(hObject, eventdata, handles)
% hObject    handle to text02 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of text02 as text
%        str2double(get(hObject,'String')) returns contents of text02 as a double


% --- Executes during object creation, after setting all properties.
function edit11_CreateFcn(hObject, eventdata, handles)
% hObject    handle to text02 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function edit12_Callback(hObject, eventdata, handles)
% hObject    handle to text02 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of text02 as text
%        str2double(get(hObject,'String')) returns contents of text02 as a double


% --- Executes during object creation, after setting all properties.
function edit12_CreateFcn(hObject, eventdata, handles)
% hObject    handle to text02 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function edit13_Callback(hObject, eventdata, handles)
% hObject    handle to text02 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of text02 as text
%        str2double(get(hObject,'String')) returns contents of text02 as a double


% --- Executes during object creation, after setting all properties.
function edit13_CreateFcn(hObject, eventdata, handles)
% hObject    handle to text02 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function edit14_Callback(hObject, eventdata, handles)
% hObject    handle to text02 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of text02 as text
%        str2double(get(hObject,'String')) returns contents of text02 as a double


% --- Executes during object creation, after setting all properties.
function edit14_CreateFcn(hObject, eventdata, handles)
% hObject    handle to text02 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end


% --- Executes on selection change in text02.
function popupmenu4_Callback(hObject, eventdata, handles)
% hObject    handle to text02 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: contents = cellstr(get(hObject,'String')) returns text02 contents as cell array
%        contents{get(hObject,'Value')} returns selected item from text02


% --- Executes during object creation, after setting all properties.
function popupmenu4_CreateFcn(hObject, eventdata, handles)
% hObject    handle to text02 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: popupmenu controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end


% --- Executes on selection change in text02.
function popupmenu5_Callback(hObject, eventdata, handles)
% hObject    handle to text02 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: contents = cellstr(get(hObject,'String')) returns text02 contents as cell array
%        contents{get(hObject,'Value')} returns selected item from text02


% --- Executes during object creation, after setting all properties.
function popupmenu5_CreateFcn(hObject, eventdata, handles)
% hObject    handle to text02 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: popupmenu controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function edit15_Callback(hObject, eventdata, handles)
% hObject    handle to text02 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of text02 as text
%        str2double(get(hObject,'String')) returns contents of text02 as a double


% --- Executes during object creation, after setting all properties.
function edit15_CreateFcn(hObject, eventdata, handles)
% hObject    handle to text02 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function edit16_Callback(hObject, eventdata, handles)
% hObject    handle to text02 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of text02 as text
%        str2double(get(hObject,'String')) returns contents of text02 as a double


% --- Executes during object creation, after setting all properties.
function edit16_CreateFcn(hObject, eventdata, handles)
% hObject    handle to text02 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function edit17_Callback(hObject, eventdata, handles)
% hObject    handle to text02 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of text02 as text
%        str2double(get(hObject,'String')) returns contents of text02 as a double


% --- Executes during object creation, after setting all properties.
function edit17_CreateFcn(hObject, eventdata, handles)
% hObject    handle to text02 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function editNomArc_Callback(hObject, eventdata, handles)
% hObject    handle to editNomArc (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of editNomArc as text
%        str2double(get(hObject,'String')) returns contents of editNomArc as a double


% --- Executes during object creation, after setting all properties.
function editNomArc_CreateFcn(hObject, eventdata, handles)
% hObject    handle to editNomArc (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end


% --- Executes on selection change in conarc.
function conarc_Callback(hObject, eventdata, handles)
% hObject    handle to conarc (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: contents = cellstr(get(hObject,'String')) returns conarc contents as cell array
%        contents{get(hObject,'Value')} returns selected item from conarc


% --- Executes during object creation, after setting all properties.
function conarc_CreateFcn(hObject, eventdata, handles)
% hObject    handle to conarc (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: listbox controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end


% --- Executes on selection change in popnomest.
function popnomest_Callback(hObject, eventdata, handles)
global InformacionSismicaRSAS1
valescogido=get(handles.popnomest,'value');
newlatest=InformacionSismicaRSAS1(valescogido,3);
newlonest=InformacionSismicaRSAS1(valescogido,4);
newaltest=InformacionSismicaRSAS1(valescogido,5);
IDEst=InformacionSismicaRSAS1(valescogido,1);
set(handles.popnomest00,'value',valescogido);
set(handles.latest,'string',newlatest);
set(handles.lonest,'string',newlonest);
set(handles.altest,'string',newaltest);
set(handles.text37,'string',IDEst);
set(handles.pbAbrirAcel,'enable','on');



function mueporseg_Callback(hObject, eventdata, handles)
 mps=str2double(get(handles.mueporseg,'string'));
 if mps<1
     MSGBOX('El valor de muestreo debe ser entero y mayor a cero','ERROR')
 else  
   deltat= 1/mps;
   textdeltat=sprintf('DT=%05.3f',deltat);
   set(handles.text07,'string',textdeltat);
 end   
 


% BUSQUEDA DE EVENTO EN CATÁLOGO SÍSMICO POR MEDIO DE LA FECHA Y HORA
function pbBuscarEvento_Callback(hObject, eventdata, handles)
global filename2 datsisenc InformacionSismicaRSAS1 fechorarchivo
%LECTURA DE DATOS PARA ARMAR ÍNDICE (FECHA Y HORA)
anioevento=get(handles.textanio,'string');
mesevento2d=get(handles.textmes,'string');
diaevento=get(handles.textdia,'string');
horareg=get(handles.texthora,'string');
minureg=get(handles.textminu,'string');    
%indiceevento=[sprintf('%04d%02d%02d%02d%02d00',anioevento,mesevento2d,diaevento,horareg,minureg)];
indiceevento=[anioevento,mesevento2d,diaevento,horareg,minureg,'00'];
uiwait(msgbox('Seleccione archivo con información sísmica','Mensaje'));

[file2,path2] = uigetfile('*.xlsx');
if file2==0
    msgbox('No seleccionó ningún archivo','Mensaje');
    close (gcbf);
  else
    filename2 = fullfile(path2,file2);
    %Importar datos de base de datos Archivo EXCEL - ESTACIONES
    [~, ~, InformacionSismicaRSAS1] = xlsread(filename2,'Estaciones-Acelerográficas','A2:L50');
    InformacionSismicaRSAS1(cellfun(@(x) ~isempty(x) && isnumeric(x) && isnan(x),InformacionSismicaRSAS1)) = {''};
    idx = cellfun(@ischar, InformacionSismicaRSAS1);
    InformacionSismicaRSAS1(idx) = cellfun(@(x) string(x), InformacionSismicaRSAS1(idx), 'UniformOutput', false);
    listaestaciones=InformacionSismicaRSAS1(:,2);
    set(handles.popnomest,'string',listaestaciones);
    set(handles.popnomest,'enable','on');
    % Clear temporary variables
    clearvars idx;
    %PROCESO DE ABIR ARCHIVO CON DATOS DEL CATÁLOGO PARA HACER BÚSQUEDA
    sheet = 'Catálogo-de-Eventos-Sísmicos';
    xlRange = '';
    fechorarchivo1=char(indiceevento);
    %importando datos del catalogo
    warndlg('Buscando Eventos. Espere un Momento','Importante','modal');
    [~, ~, data] = xlsread(filename2, sheet, xlRange);
    data(cellfun(@(x) ~isempty(x) && isnumeric(x) && isnan(x),data)) = {''};
    % Replace blank cells with 0.0
    R = cellfun(@(x) isempty(x) || (ischar(x) && all(x==' ')),data);
    data(R) = {0.0}; % Replace blank cells
    idx = cellfun(@ischar, data);
    data(idx) = cellfun(@(x) string(x), data(idx), 'UniformOutput', false);
    numtoteve=size(data);
    numabus{1}=str2num((fechorarchivo1))-300;
    numabus{2}=str2num((fechorarchivo1))-200;
    numabus{3}=str2num((fechorarchivo1))-100; 
    numabus{4}=str2num(fechorarchivo1);
    numabus{5}=str2num((fechorarchivo1))+100;
    numabus{6}=str2num((fechorarchivo1))+200;
    numabus{7}=str2num((fechorarchivo1))+300;
    b=1;
    for ind = 1 : numtoteve(1)
     if isequal(data(ind,1),numabus(1));
        ubieveigual(b)=ind;
        b=b+1;
     end;  
     if isequal(data(ind,1),numabus(2));
        ubieveigual(b)=ind;
        b=b+1;
     end;   
     if isequal(data(ind,1),numabus(3));
        ubieveigual(b)=ind;
        b=b+1;
     end;   
     if isequal(data(ind,1),numabus(4));
        ubieveigual(b)=ind;
        b=b+1;
     end;   
     if isequal(data(ind,1),numabus(5));
        ubieveigual(b)=ind;
        b=b+1;
     end;   
     if isequal(data(ind,1),numabus(6));
        ubieveigual(b)=ind;
        b=b+1;
     end; 
     if isequal(data(ind,1),numabus(7));
        ubieveigual(b)=ind;
        b=b+1;
     end;   
    end;
    if b == 1
       set(handles.pumEventos,'String','No hay evento con esa fecha/hora');
       msgbox('Edite la fecha para volver a buscar');
    elseif b > 1 
       for ind2=1:b-1
        ind=ubieveigual(ind2);
        [v1,v2,v3,v4,v5,v6,v7,v8,v9,v10,v11,v12,v13,v14,v15,v16,v17,v18,v19,v20] = data {ind,:};
        v1=num2str(v1);%indice
        if ischar(v2)
           v2=v2;
           v3=v3;
           v4=v4;
           v5=v5;
           v6=v6;
           v7=v7;
        else
           if isnumeric(v2)
              v2 = num2str(v2);%año
              v3 = num2str(v3);%mes
              v4 = num2str(v4);%dia
              v5 = num2str(v5);%hora
              v6 = num2str(v6);%min
              v7 = num2str(v7);%seg 
           else
              v2 = char(v2);%año
              v3 = char(v3);%mes
              v4 = char(v4);%dia
              v5 = char(v5);%hora
              v6 = char(v6);%min
              v7 = char(v7);%seg 
           end
        end  
        v8=num2str(v8);%Lat.
        v9=num2str(v9);%Long.
        v10=num2str(v10);%Prof.
        v16=num2str(v16);%Magn.
        datsisenc{ind2,1}=v1;%indice
        datsisenc{ind2,2}=v2;%año
        datsisenc{ind2,3}=v3;%mes
        datsisenc{ind2,4}=v4;%dia
        datsisenc{ind2,5}=v5;%hora
        datsisenc{ind2,6}=v6;%min
        datsisenc{ind2,7}=v7;%seg
        datsisenc{ind2,8}=v8;%Lat.
        datsisenc{ind2,9}=v9;%Long.
        datsisenc{ind2,10}=v10;%Prof.
        datsisenc{ind2,11}=v16;%Magn.
        datsisenc{ind2,12}=v17;%Unid Magn.
        datsisenc{ind2,13}=v18;%Fuente
        datsisenc{ind2,14}=v20;%Ubicacion
        datpopup{ind2} = strcat(v1,' Lat:',v8,' Lon:',v9,' Prof:',v10,' Mag:',v16,v17,' Ub:',v20,' F:',v18);
       end
        set(handles.pumEventos,'Enable','on');    
        set(handles.pumEventos,'String',datpopup); 
    end
end

%Después de seleccionar un evento, leo datos y asigno a los cuadros de
%texto
function pumEventos_Callback(hObject, eventdata, handles)
global datsisenc 
listaeventos=get(handles.pumEventos,'string');
pos1=get(handles.pumEventos,'Value');
datevesis = char(listaeventos(pos1));
datsisenc(1,:) = datsisenc(pos1,:);
v2=datsisenc(1,2);%año
v3=datsisenc(1,3);%mes
v4=datsisenc(1,4);%dia
v5=datsisenc(1,5);%hora
v6=datsisenc(1,6);%minuto
v7=datsisenc(1,7);%segundo
v8=datsisenc(1,8);%Latitud
v9=datsisenc(1,9);%Longitud
v10=datsisenc(1,10);%Profundidad
v11=datsisenc(1,11);%Magnitud
v12=datsisenc(1,12);%Unidad Magnitud
v13=datsisenc(1,13);%Fuente
v14=datsisenc(1,14);%Ubicación
set(handles.textanio,'string',v2);
set(handles.textmes,'string',v3);
set(handles.textdia,'string',v4);
set(handles.texthora,'string',v5);
set(handles.textminu,'string',v6);
set(handles.lateve,'string',v8);
set(handles.loneve,'string',v9);
set(handles.proeve,'string',v10);
set(handles.mageve,'string',v11);
set(handles.unimageve,'string',v12);
set(handles.fueeve,'string',v13);
set(handles.ubieve,'string',v14);




% --- Executes during object creation, after setting all properties.
function pumEventos_CreateFcn(hObject, eventdata, handles)
% hObject    handle to pumEventos (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: popupmenu controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function fueeve_Callback(hObject, eventdata, handles)
% hObject    handle to fueeve (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of fueeve as text
%        str2double(get(hObject,'String')) returns contents of fueeve as a double


% --- Executes during object creation, after setting all properties.
function fueeve_CreateFcn(hObject, eventdata, handles)
% hObject    handle to fueeve (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function ubieve_Callback(hObject, eventdata, handles)
% hObject    handle to ubieve (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of ubieve as text
%        str2double(get(hObject,'String')) returns contents of ubieve as a double


% --- Executes during object creation, after setting all properties.
function ubieve_CreateFcn(hObject, eventdata, handles)
% hObject    handle to ubieve (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function edit25_Callback(hObject, eventdata, handles)
% hObject    handle to edit25 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of edit25 as text
%        str2double(get(hObject,'String')) returns contents of edit25 as a double


% --- Executes during object creation, after setting all properties.
function edit25_CreateFcn(hObject, eventdata, handles)
% hObject    handle to edit25 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end


% --- Executes on selection change in popnomest00.
function popnomest00_Callback(hObject, eventdata, handles)
global InformacionSismicaRSAS1
valescogido=get(handles.popnomest00,'value');
newlatest=InformacionSismicaRSAS1(valescogido,3);
newlonest=InformacionSismicaRSAS1(valescogido,4);
newaltest=InformacionSismicaRSAS1(valescogido,5);
IDEst=InformacionSismicaRSAS1(valescogido,1);
set(handles.popnomest,'value',valescogido);
set(handles.latest,'string',newlatest);
set(handles.lonest,'string',newlonest);
set(handles.altest,'string',newaltest);
set(handles.text37,'string',IDEst);
set(handles.pbAbrirAcel,'enable','on')




% --- Executes during object creation, after setting all properties.
function popnomest00_CreateFcn(hObject, eventdata, handles)
% hObject    handle to popnomest00 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: popupmenu controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end
