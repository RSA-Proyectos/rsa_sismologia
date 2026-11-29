function varargout = AcelRSA(varargin)
% ACELRSA MATLAB code for AcelRSA.fig
%      ACELRSA, by itself, creates a new ACELRSA or raises the existing
%      singleton*.
%
%      H = ACELRSA returns the handle to a new ACELRSA or the handle to
%      the existing singleton*.
%
%      ACELRSA('CALLBACK',hObject,eventData,handles,...) calls the local
%      function named CALLBACK in ACELRSA.M with the given input arguments.
%
%      ACELRSA('Property','Value',...) creates a new ACELRSA or raises the
%      existing singleton*.  Starting from the left, property value pairs are
%      applied to the GUI before AcelRSA_OpeningFcn gets called.  An
%      unrecognized property name or invalid value makes property application
%      stop.  All inputs are passed to AcelRSA_OpeningFcn via varargin.
%
%      *See GUI Options on GUIDE's Tools menu.  Choose "GUI allows only one
%      instance to run (singleton)".
%
% See also: GUIDE, GUIDATA, GUIHANDLES

% Edit the above text to modify the response to help AcelRSA

% Last Modified by GUIDE v2.5 06-Aug-2021 15:57:21

% Begin initialization code - DO NOT EDIT
gui_Singleton = 1;
gui_State = struct('gui_Name',       mfilename, ...
                   'gui_Singleton',  gui_Singleton, ...
                   'gui_OpeningFcn', @AcelRSA_OpeningFcn, ...
                   'gui_OutputFcn',  @AcelRSA_OutputFcn, ...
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


% --- Executes just before AcelRSA is made visible.
function AcelRSA_OpeningFcn(hObject, eventdata, handles, varargin)
% This function has no output args, see OutputFcn.
% hObject    handle to figure
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)
% varargin   command line arguments to AcelRSA (see VARARGIN)
% Choose default command line output for AcelRSA
handles.output = hObject;
% Update handles structure
guidata(hObject, handles);
% UIWAIT makes AcelRSA wait for user response (see UIRESUME)
% uiwait(handles.figure1);


 
% --- Outputs from this function are returned to the command line.
function varargout = AcelRSA_OutputFcn(hObject, eventdata, handles) 
% varargout  cell array for returning output args (see VARARGOUT);
% hObject    handle to figure
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Get default command line output from handles structure
varargout{1} = handles.output;


function archivoEVT_Callback(hObject, eventdata, handles)
% hObject    handle to archivoEVT (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of archivoEVT as text
%        str2double(get(hObject,'String')) returns contents of archivoEVT as a double


% --- Executes during object creation, after setting all properties.
function archivoEVT_CreateFcn(hObject, eventdata, handles)
% hObject    handle to archivoEVT (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
%if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
%    set(hObject,'BackgroundColor','white');
%end

% --- Boton Abrir EVT muestra cuadro de dialogo para seleccionar archivo a
% abrir
function AbrirEvt_Callback(hObject, eventdata, handles)
global dirtra
persistent lastPath path1
%Identifico directorio de trabajo handles.
dirtrayarcxlsx=get(handles.archivoXLSX,'string');
[dirarcxlsx,name2,ext2] = fileparts(dirtrayarcxlsx);
%Proceso para grbar última carpeta
if isempty(lastPath) 
    lastPath = 0;
end    
if lastPath == 0
  [file1,path1] = uigetfile('*.evt');
else
  [file1,path1] = uigetfile([lastPath '*.evt']);
end
if path1 ~= 0
    lastPath = path1;
end
%command = ['cd ' dirtra];
%status = system(command);


if file1==0 
  set(handles.FecHorArc,'enable','off');
  set(handles.FecHorArc,'string','Sin Ingresar archivo EVT');
  set(handles.archivoEVT,'string','Sin Ingresar archivo EVT');
 else
    diryarcevt = fullfile(path1,file1); 
    command = ['copy ' diryarcevt ' ' dirtra];%
    status = system(command);
    %Se Genera acelerogramas sin filtro con unidades en gals
    command = ['KW2CNTS32.exe ' file1 ' -N -C1 -1 -G'];%
    status = system(command);
    command = ['KW2CNTS32.exe ' file1 ' -N -C1 -2 -G'];
    status = system(command);
    command = ['KW2CNTS32.exe ' file1 ' -N -C1 -3 -G'];
    status = system(command);
    command = ['KW2ASC32.exe ' file1 ' -H'];
    status = system(command);
    nomfil= file1(1:end-4);
    nomarchC1= [nomfil '.1g1'];
    nomarchC2= [nomfil '.2g2'];
    nomarchC3= [nomfil '.3g3'];
    nomarchenc= [nomfil '.HDR'];
    %Leyendo datos de acelerógrafos 1ro lectura acelerogramas 
    
    if exist(nomarchC1, 'file') == 2
        Y1 = load (nomarchC1);%archivo existe se pasa datos 
    else
        % Archivo no existe, Crear el archivo vacío
        fid = fopen(nomarchC1, 'w');
        if fid == -1
            error('No se pudo crear el archivo.');
        end
        fclose(fid);
    end
    if exist(nomarchC2, 'file') == 2
        Y2 = load (nomarchC2);%archivo existe se pasa datos 
    else
        % Archivo no existe, Crear el archivo vacío
        fid = fopen(nomarchC2, 'w');
        if fid == -1
            error('No se pudo crear el archivo.');
        end
        fclose(fid);
    end
    if exist(nomarchC3, 'file') == 2
        Y3 = load (nomarchC3);%archivo existe se pasa datos 
    else
        % Archivo no existe, Crear el archivo vacío
        fid = fopen(nomarchC3, 'w');
        if fid == -1
            error('No se pudo crear el archivo.');
        end
        fclose(fid);
    end    
     
    fid=fopen(nomarchenc,'r');
    ind1=1;
    while 1
       tline = fgetl(fid);
       if ~ischar(tline), break, end
       %disp(tline);
       encabezado{ind1}=tline;
       ind1=ind1+1;
    end
    fclose(fid);
    set(handles.archivoEVT,'string',fullfile(path1,file1));%Guardo en cuadro de texto
    %Se lee metadatos del archivo para saber la fecha y hora de creación
    x = dir(fullfile(path1,file1));
    set(handles.FecHorArc,'string',x.date); %Se obtiene fecha de creación del archivo.
    textofh=strsplit(x.date,' ');
    %Asigno datos de fecha y hora a cada variable
    fecha=char(textofh(1));
    hora=char(textofh(2));
    diaevento=fecha(1:2);
    mesevento=fecha(4:6);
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
    %Activo elementos para trabajar
    set(handles.FecHorArc,'enable','on');% activo fecha-hora para editar
    set(handles.AbrirXLSX,'enable','on');% activo boton de busqueda
    set(handles.pushbutton10,'enable','on');% activo boton de continuar sin buscar
    set(handles.pushbutton9,'enable','on'); % activo boton Actualizar archivo de Inf
    %Genero Nuevo Nombre de archivo en funcion de fecha de creación del archivo
    %Para buscar en el catálogo sísmico
    fechorarchivo=[anioevento,mesevento2d,diaevento,horareg,minureg,'00'];
    set(handles.FecHorABuscar,'string',fechorarchivo);
%Leo información, cargo en cuadros de texto y Dibujo los acelerogramas:
     
% Buscamos textos en primeras filas
          fila3=char(encabezado(3));
          fila4=char(encabezado(4));
          numserie=fila3(end-3:end);
          modequipo=fila4(1:6);
          cini=strfind(fila4,'Stn: ');
          cfin=strfind(fila4,'Site:');
          nomestevt=fila4(cini+5:cfin-1);

          %TEXTOS A BUSCAR EN TODO EL ARCHIVO
          textoBuscadoN0 = 'Comment:';
          textoBuscado1 = 'Event Start Time:';
          textoBuscado2 = 'Event Trigger Time:';
          textoBuscado3 = 'Samples per second:';
          textoBuscado4 = 'Chan ID:';
          textoBuscado5 = 'Sensors:';
          textoBuscado6 = 'Gain:';
          textoBuscado7 = 'Fullscale';
          textoBuscado8 = 'Sensitivity:';
          textoBuscado9 = 'Damping:';
          textoBuscado10 = 'NatFreq:';
          % Inicializamos una variable para el resultado
          valorEncontradoN0 = '';
          valorEncontrado1 = '';
          valorEncontrado2 = '';
          valorEncontrado3 = '';
          valoresEncontrados4 = [];
          valoresEncontrados5 = [];
          valoresEncontrados6 = [];
          valoresEncontrados7 = [];
          valoresEncontrados8 = [];
          valoresEncontrados9 = [];
          valoresEncontrados10 = [];
          % Iterar sobre las líneas del arreglo
          for i = 1:length(encabezado)
          % Busco si en una linea esta el tecto buscado N0
           if contains(encabezado{i}, textoBuscadoN0)
            % Extraer la parte del texto después del texto buscado
            valorEncontradoN0 = strrep(encabezado{i}, textoBuscadoN0, '');
            valorEncontradoN0 = strtrim(valorEncontradoN0); % Eliminar espacios en blanco
            comentarioE=valorEncontradoN0; % Fecha y Hora de Inicio del registro 
           end
          % Buscar si la línea contiene el texto buscado 1
           if contains(encabezado{i}, textoBuscado1)
            % Extraer la parte del texto después del texto buscado
            valorEncontrado1 = strrep(encabezado{i}, textoBuscado1, '');
            valorEncontrado1 = strtrim(valorEncontrado1); % Eliminar espacios en blanco
            fechorstar=valorEncontrado1; % Fecha y Hora de Inicio del registro 
           end
           if contains(encabezado{i}, textoBuscado2)
            % Extraer la parte del texto después del texto buscado
            valorEncontrado2 = strrep(encabezado{i}, textoBuscado2, '');
            valorEncontrado2 = strtrim(valorEncontrado2); % Eliminar espacios en blanco
            fechortrigger=valorEncontrado2; % Fecha y Hora inicio de movimiento 
           end
           if contains(encabezado{i}, textoBuscado3)
            % Extraer la parte del texto después del texto buscado
            valorEncontrado3 = strrep(encabezado{i}, textoBuscado3, '');
            valorEncontrado3 = strtrim(valorEncontrado3); % Eliminar espacios en blanco
            NMS=str2double(valorEncontrado3); % Muestreo del equipo 
           end
           if contains(encabezado{i}, textoBuscado4)
            % Extraer la parte del texto después del texto buscado
            valorEncontrado4 = strrep(encabezado{i}, textoBuscado4, '');
            valorEncontrado4 = strtrim(valorEncontrado4); % Eliminar espacios en blanco
            % Usar una expresión regular para extraer los textos (palabras separadas por comas)
            valoresEncontrados4 = regexp(valorEncontrado4, '\w+', 'match'); % Encuentra palabras
            % Asignación según cantidad de elementos
            numElementos = numel(valoresEncontrados4);
            % Asignar con valores por defecto
            nomcanal1 = 'sdC1';
            nomcanal2 = 'sdC2';
            nomcanal3 = 'sdC3';
            if numElementos >= 1
                nomcanal1 = valoresEncontrados4{1};
            end
            if numElementos >= 2
                nomcanal2 = valoresEncontrados4{2};
            end
            if numElementos >= 3
                nomcanal3 = valoresEncontrados4{3};
            end
          end
           if contains(encabezado{i}, textoBuscado5)
            % Extraer la parte del texto después del texto buscado
            valorEncontrado5 = strrep(encabezado{i}, textoBuscado5, '');
            valorEncontrado5 = strtrim(valorEncontrado5); % Eliminar espacios en blanco
            tiposensor=valorEncontrado5; % Tipo de sensor del equipo 
           end
           if contains(encabezado{i}, textoBuscado6)
            % Extraer la parte del texto después del texto buscado
            valorEncontrado6 = strrep(encabezado{i}, textoBuscado6, '');
            valorEncontrado6 = strtrim(valorEncontrado6); % Eliminar espacios en blanco
             % Usar una expresión regular para extraer los números
            numerosEncontrados6 = sscanf(valorEncontrado6, '%d'); % Asigno números en formato char a texto
            % Convirtiendo en números dentro de un arreglo
            GainC1 = numerosEncontrados6(1);
            GainC2 = numerosEncontrados6(2);
            GainC3 = numerosEncontrados6(3);
           end
           if contains(encabezado{i}, textoBuscado7)
            % Extraer la parte del texto después del texto buscado
            valorEncontrado7 = strrep(encabezado{i}, textoBuscado7, '');
            valorEncontrado7 = strtrim(valorEncontrado7); % Eliminar espacios en blanco
            % Usar una expresión regular para extraer los números
            numerosEncontrados7 = regexp(valorEncontrado7, '\d+\.\d+', 'match'); % Encuentra números decimales
            % Convertir de texto a números
            numerosEncontrados7 = str2double(numerosEncontrados7); % Convertir a valores numéricos
            fullscC1 = numerosEncontrados7(1);
            fullscC2 = numerosEncontrados7(2);
            fullscC3 = numerosEncontrados7(3);
           end
           if contains(encabezado{i}, textoBuscado8)
            % Extraer la parte del texto después del texto buscado
            valorEncontrado8 = strrep(encabezado{i}, textoBuscado8, '');
            valorEncontrado8 = strtrim(valorEncontrado8); % Eliminar espacios en blanco
            % Usar una expresión regular para extraer los números
            numerosEncontrados8 = regexp(valorEncontrado8, '\d+\.\d+', 'match'); % Encuentra números decimales
            % Convertir de texto a números
            numerosEncontrados8 = str2double(numerosEncontrados8); % Convertir a valores numéricos
            SensitiC1 = numerosEncontrados8(1);
            SensitiC2 = numerosEncontrados8(2);
            SensitiC3 = numerosEncontrados8(3);
           end
           if contains(encabezado{i}, textoBuscado9)
            % Extraer la parte del texto después del texto buscado
            valorEncontrado9 = strrep(encabezado{i}, textoBuscado9, '');
            valorEncontrado9 = strtrim(valorEncontrado9); % Eliminar espacios en blanco
            % Usar una expresión regular para extraer los números
            numerosEncontrados9 = regexp(valorEncontrado9, '\d+\.\d+', 'match'); % Encuentra números decimales
            % Convertir de texto a números
            numerosEncontrados9 = str2double(numerosEncontrados9); % Convertir a valores numéricos
            DampC1 = numerosEncontrados9(1);
            DampC2 = numerosEncontrados9(2);
            DampC3 = numerosEncontrados9(3);            
           end
           if contains(encabezado{i}, textoBuscado10)
            % Extraer la parte del texto después del texto buscado
            valorEncontrado10 = strrep(encabezado{i}, textoBuscado10, '');
            valorEncontrado10 = strtrim(valorEncontrado10); % Eliminar espacios en blanco
            % Usar una expresión regular para extraer los números
            numerosEncontrados10 = regexp(valorEncontrado10, '\d+\.\d+', 'match'); % Encuentra números decimales
            % Convertir de texto a números
            numerosEncontrados10 = str2double(numerosEncontrados10); % Convertir a valores numéricos
            NatFreqC1 = numerosEncontrados10(1);
            NatFreqC2 = numerosEncontrados10(2);
            NatFreqC3 = numerosEncontrados10(3);            
            break; % Salir del bucle una vez encontrado
           end
          end
 % leido información de equipo y configuración
 
 %subo datos a mostrar en pantalla

    set(handles.text15,'string',numserie);
    set(handles.text28,'string',modequipo);
    set(handles.text12,'String',nomestevt);
    set(handles.edit5,'String',NMS);
    set(handles.text30,'String',comentarioE);
    set(handles.text32,'String',fechortrigger);
    set(handles.UnidadAcel,'enable','on'); % Unidad de Aceleración
    set(handles.edit5,'enable','on'); % Muestreo: Numero de datos por segundo
    listaunidadacel=get(handles.UnidadAcel,'string');
    uniacel=listaunidadacel(1);
    set(handles.popupmenu5,'Enable','on'); % Canal 1
    set(handles.popupmenu6,'Enable','on'); % Canal 2
    set(handles.popupmenu7,'Enable','on'); % Canal 3
    opcp5 = get(handles.popupmenu5, 'String');
    opcp6 = get(handles.popupmenu6, 'String');
    opcp7 = get(handles.popupmenu7, 'String');
    %Se pone el nombre de cada canal
    idx = find(strcmp(opcp5, nomcanal1));
    if ~isempty(idx)
      % Si se encuentra, seleccionar la opción correspondiente
      set(handles.popupmenu5, 'Value', idx);
    else
     % Si no se encuentra, seleccionar "SDC1" si está en la lista
    idx_sdc1 = find(strcmp(opcp5, 'SDC1'));
       if ~isempty(idx_sdc1)
           set(handles.popupmenu5, 'Value', idx_sdc1);
       end
    end

    idx = find(strcmp(opcp6, nomcanal2));
    if ~isempty(idx)
      % Si se encuentra, seleccionar la opción correspondiente
      set(handles.popupmenu6, 'Value', idx);
    else
     % Si no se encuentra, seleccionar "SDC2" si está en la lista
    idx_sdc1 = find(strcmp(opcp6, 'SDC2'));
       if ~isempty(idx_sdc1)
           set(handles.popupmenu6, 'Value', idx_sdc1);
       end
    end

    idx = find(strcmp(opcp7, nomcanal3));
    if ~isempty(idx)
      % Si se encuentra, seleccionar la opción correspondiente
      set(handles.popupmenu7, 'Value', idx);
    else
     % Si no se encuentra, seleccionar "SDC3" si está en la lista
    idx_sdc1 = find(strcmp(opcp6, 'SDC3'));
       if ~isempty(idx_sdc1)
           set(handles.popupmenu7, 'Value', idx_sdc1);
       end
    end



    NDD = length(Y1);
    inidom = 0;
    findom = NDD/NMS;
    deltat= 1/NMS;
    X= 0:deltat:findom-deltat;
    Y1=Y1';
    Y2=Y2';
    Y3=Y3';
    %Dibujando acelerogramas de 3 canales
    axes(handles.axes2);
    plot(X,Y1);
    grid on;
    title([file1 ' de ' fechorarchivo]);
    ylabel(['Aceleración ' uniacel],'FontSize',8);
    legend([nomestevt ' Canal 1']);
    axes(handles.axes3);
    plot(X,Y2);
    grid on;
    ylabel(['Aceleración ' uniacel],'FontSize',8);
    legend([nomestevt ' Canal 2']);  
    axes(handles.axes4);
    plot(X,Y3);
    grid on;
    ylabel(['Aceleración ' uniacel],'FontSize',8);
    legend([nomestevt ' Canal 3']);
    xlabel('t_{segundos}');
    %Borro archivos temporales
    command = ['Del ' nomfil '.*'];
    status = system(command);
    

end    


   
function FecHorArc_Callback(hObject, eventdata, handles)
x.date=get(handles.FecHorArc,'string');
textofh=strsplit(x.date,' ')
fecha=char(textofh(1));
hora=char(textofh(2));
diaevento=fecha(1:2);
mesevento=fecha(4:6);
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
fechorarchivo=[anioevento,mesevento2d,diaevento,horareg,minureg,'00'];
set(handles.FecHorABuscar,'string',fechorarchivo);


function FecHorArc_CreateFcn(hObject, eventdata, handles)
% hObject    handle to FecHorArc (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function archivoXLSX_Callback(hObject, eventdata, handles)
% hObject    handle to archivoXLSX (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)
% Hints: get(hObject,'String') returns contents of archivoXLSX as text
%        str2double(get(hObject,'String')) returns contents of archivoXLSX as a double

% --- Executes during object creation, after setting all properties.
function archivoXLSX_CreateFcn(hObject, eventdata, handles)
% hObject    handle to archivoXLSX (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end


% --- Executes on button press in AbrirXLSX.
function AbrirXLSX_Callback(hObject, eventdata, handles)
%Declaro variables global que guardarán lista estaciones y sismos encontrados
%Esta información pasara a otros bloques
global InformacionSismicaRSAS1 datsisenc
%Esta funció  abre el archivo de Excel que contenga:
%el catalogo sismico, listado de estaciones y el catálogo de Acelerógrafos
%Abro Datos de Estaciones y acelerogramas
filename2=char(get(handles.archivoXLSX,'string'));
set(handles.text7,'Visible','on');
%Importar datos de base de datos Archivo EXCEL - ESTACIONES
[~, ~, InformacionSismicaRSAS1] = xlsread(filename2,'Estaciones-Acelerográficas','A2:L50');
InformacionSismicaRSAS1(cellfun(@(x) ~isempty(x) && isnumeric(x) && isnan(x),InformacionSismicaRSAS1)) = {''};
idx = cellfun(@ischar, InformacionSismicaRSAS1);
InformacionSismicaRSAS1(idx) = cellfun(@(x) string(x), InformacionSismicaRSAS1(idx), 'UniformOutput', false);
listaestaciones=InformacionSismicaRSAS1(:,2);
% Clear temporary variables
clearvars idx;
set(handles.popupmenu3,'String',listaestaciones);

    %Buscar evento sísmico en el catálogo.
    %Declaro variable global que tiene los sismos de encontrados
    sheet = 'Catálogo-de-Eventos-Sísmicos';
    xlRange = '';
    fechorarchivo1=char(get(handles.FecHorABuscar,'string'));
    %importando datos del catalogo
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
    warndlg('Cargando datos para busqueda. Espere un Momento','Importante');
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
       set(handles.popupmenu2,'String',[fechorarchivo1 ' Sin Ubicación']);
       msgbox('Edite la fecha para volver a buscar o continue');
       v1=num2str(fechorarchivo1);
       datevesis=v1;
       datpopup{1} = strcat(v1,' Lat:',' -',' Lon:',' -',' Prof:',' -',' Mag:',' -',' -',' Ub:',' -',' F:',' -');
       datsisenc{1,1}=v1;%indice
       datsisenc{1,2}=v1(1:4);%año
       datsisenc{1,3}=v1(5:6);%mes
       datsisenc{1,4}=v1(7:8);%dia
       datsisenc{1,5}=v1(9:10);%hora
       datsisenc{1,6}=v1(11:12);%min
       datsisenc{1,7}=v1(13:14);%seg
       datsisenc{1,8}=' - ';%Lat.
       datsisenc{1,9}=' - ';%Long.
       datsisenc{1,10}=' - ';%Prof.
       datsisenc{1,11}=' - ';%Magn.
       datsisenc{1,12}=' - ';%Unid Magn.
       datsisenc{1,13}=' - ';%Fuente
       datsisenc{1,14}=' - ';%Ubicacion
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
        datpopup{ind2} = strcat(v1,' Lat:',v8,' Lon:',v9,' Prof:',v10,' Mag:',v16,v17,' Ub:',v20,' F:',v18);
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
       end
    end


set(handles.popupmenu2,'String',datpopup); 
set(handles.pushbutton5,'Enable','on');
set(handles.text7,'string','Seleccione evento a asignar a Registro');
set(handles.text7,'String','Proceso Terminado Seleccione Evento');
set(handles.text7,'FontSize',8);

% --- Executes on selection change in popupmenu2.
function popupmenu2_Callback(hObject, eventdata, handles)
set(handles.pushbutton5,'Enable','on');


% --- Executes during object creation, after setting all properties.
function popupmenu2_CreateFcn(hObject, eventdata, handles)
% hObject    handle to popupmenu2 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: popupmenu controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end


% --- Executes on selection change in popupmenu3.
function popupmenu3_Callback(hObject, eventdata, handles)
global InformacionSismicaRSAS1 datsisenc
listaestaciones=get(handles.popupmenu3,'string');
valescogido=get(handles.popupmenu3,'value');
newnomest=listaestaciones(valescogido);
newlatest=InformacionSismicaRSAS1(valescogido,3);
newlonest=InformacionSismicaRSAS1(valescogido,4);
newaltest=InformacionSismicaRSAS1(valescogido,5);
IDEst=InformacionSismicaRSAS1(valescogido,1);
datsisenc{1,15}=newnomest;%Nombre de estación
set(handles.edit7,'string',newlatest);%Latitud de estación
set(handles.edit8,'string',newlonest);%Longitud de estación
set(handles.edit9,'string',newaltest);% Altura sobre el nivel del mar de estación
set(handles.text12,'String',IDEst);% Guarda el ID de la Estación
  
   
function popupmenu3_CreateFcn(hObject, eventdata, handles)
% hObject    handle to popupmenu3 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: popupmenu controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end
% --- If Enable == 'on', executes on mouse press in 5 pixel border.
% --- Otherwise, executes on mouse press in 5 pixel border or over popupmenu3.

function pushbutton5_Callback(hObject, eventdata, handles)
%leemos información y Genera archivos desde el evt.
global datsisenc Y1 dirtra
  pathandfile=get(handles.archivoEVT,'string');
  [path1,name,ext] = fileparts(pathandfile);
  file = [name ext];
  dirtrayarcxlsx=char(get(handles.archivoXLSX,'string'));
  [dirarcxlsx,name2,ext2] = fileparts(dirtrayarcxlsx);
  %Copia de archivo a area de trabajo
  command = ['copy ' pathandfile ' ' dirtra];%
  status = system(command);
  if isempty(datsisenc) %Opción para procesar sin buscar en catálogo sísmico
    nuevonom=name;
   else
    listaeventos=get(handles.popupmenu2,'string');
    pos1=get(handles.popupmenu2,'Value');
    datevesis = char(listaeventos(pos1));
    datsisenc(1,:) = datsisenc(pos1,:);
    %GENERO NUEVO NOMBRE DE ARCHIVO PARA PROCESAMIINTO y renombro archivo
    %evt
    nuevonom = datevesis(1:12);
    command = ['rename ' file ' ' nuevonom '.EVT'];
    status = system(command);
  end
  lisestaciones=get(handles.popupmenu3,'string');
  pos2=get(handles.popupmenu3,'Value');
  nomest = char(lisestaciones(pos2));
  listaunidades=get(handles.UnidadAcel,'string');
  pos3=get(handles.UnidadAcel,'Value');
  uniacel= char(listaunidades(pos3));
  %Se Genera acelerogramas sin filtro con unidades en gals
  command = ['KW2CNTS32.exe ' nuevonom '.evt ' '-N -C1 -1 -G'];%
  status = system(command);
  command = ['KW2CNTS32.exe ' nuevonom '.evt ' '-N -C1 -2 -G'];
  status = system(command);
  command = ['KW2CNTS32.exe ' nuevonom '.evt ' '-N -C1 -3 -G'];
  status = system(command);
  nomarchC1= [nuevonom '.1g1'];
  nomarchC2= [nuevonom '.2g2'];
  nomarchC3= [nuevonom '.3g3'];
  nomarchenc= [nuevonom '.SHG'];
  %Leyendo datos de acelerógrafos  
  Y1 = load (nomarchC1);
  Y2 = load (nomarchC2);
  Y3 = load (nomarchC3); 
  fid=fopen(nomarchenc,'r');
  ind1=1;
   while 1
       tline = fgetl(fid);
       if ~ischar(tline), break, end
       %disp(tline);
       encabezado{ind1}=tline;
       ind1=ind1+1;
   end
  fclose(fid);
  %bloque Crea una carpeta y Mueve los archivos a esta carpeta
  path1=[path1 '\' nuevonom]
  command = ['MKDIR ' path1];
  status = system(command);
  command = ['Move ' nuevonom '.* ' path1];
  status = system(command);
  set(handles.text26,'string',path1);
  fila2=char(encabezado(2));
  fila3=char(encabezado(3));
  fila4=char(encabezado(4));
  cini=strfind(fila3,'ID: ');
  cfin=strfind(fila3,',');
  numserie=str2num(fila2(end-4:end));
  nomestevt=fila3(cini+4:cfin-1);
  NMS=str2num(fila4(end-3:end));
  set(handles.text15,'string',numserie);
  set(handles.text12,'String',nomestevt);
  set(handles.edit5,'String',NMS);
  set(handles.UnidadAcel,'enable','on'); % Unidad de Aceleración
  set(handles.edit5,'enable','on');      % Muestreo: Numero de datos por segundo
  set(handles.popupmenu3,'Enable','on'); % Lista Estaciones
  set(handles.popupmenu5,'Enable','on'); % Canal 1
  set(handles.popupmenu6,'Enable','on'); % Canal 2
  set(handles.popupmenu7,'Enable','on'); % Canal 3
  NDD = length(Y1);
  inidom = 0;
  findom = NDD/NMS;
  deltat= 1/NMS;
  X= 0:deltat:findom-deltat;
  Y1=Y1';
  Y2=Y2';
  Y3=Y3';
  %Dibujando acelerogramas de 3 canales
  axes(handles.axes2);
  plot(X,Y1);
  grid on;
  title(datevesis);
  ylabel(['Aceleración ' uniacel]);
  legend([nomestevt ' Canal 1']);
  axes(handles.axes3);
  plot(X,Y2);
  grid on;
  ylabel(['Aceleración ' uniacel]);
  legend([nomestevt ' Canal 2']);  
  axes(handles.axes4);
  plot(X,Y3);
  grid on;
  ylabel(['Aceleración ' uniacel]);
  legend([nomestevt ' Canal 3']);
  xlabel('Tiempo seg.');
  set(handles.pushbutton6,'Enable','on');
 
 
      

% --- Executes on selection change in UnidadAcel.
function UnidadAcel_Callback(hObject, eventdata, handles)
% hObject    handle to UnidadAcel (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: contents = cellstr(get(hObject,'String')) returns UnidadAcel contents as cell array
%        contents{get(hObject,'Value')} returns selected item from UnidadAcel


% --- Executes during object creation, after setting all properties.
function UnidadAcel_CreateFcn(hObject, eventdata, handles)
% hObject    handle to UnidadAcel (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: popupmenu controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function edit5_Callback(hObject, eventdata, handles)
% hObject    handle to edit5 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of edit5 as text
%        str2double(get(hObject,'String')) returns contents of edit5 as a double


% --- Executes during object creation, after setting all properties.
function edit5_CreateFcn(hObject, eventdata, handles)
% hObject    handle to edit5 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end


% --- Executes on button press in pushbutton6 - GENERAR REPORTE.
%Guarda datos para ir al graficador y aplicador de correcciones y filtros
%para el reporte
function pushbutton6_Callback(hObject, eventdata, handles)
global datsisenc Y1 dirtra fechorarchivo
if isempty(datsisenc)
  fechorarchivo=get(handles.FecHorABuscar,'string');
  v2=str2double(fechorarchivo(1:4));
  v3=str2double(fechorarchivo(5:6));
  v4=str2double(fechorarchivo(7:8));
  v5=str2double(fechorarchivo(9:10));
  v6=str2double(fechorarchivo(11:12));
  v7=str2double(fechorarchivo(13:14));
  fechasismo = sprintf('%4d/%02d/%02d',v2,v3,v4);
  horsis = sprintf('%02d:%02d:%05.2f',v5,v6,v7);
  datevesis = 'Registro sin asignar Sismo';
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
  horsis = sprintf('%02d:%02d:%05.2f',v5,v6,v7);
  listaeventos=get(handles.popupmenu2,'string');
  pos1=get(handles.popupmenu2,'Value');
  datevesis = char(listaeventos(pos1)); 
  nuevonom = datevesis(5:12);
  path1=get(handles.text26,'string');
  pathyfile=[path1 '\' nuevonom '.evt'];
end
listaestaciones=get(handles.popupmenu3,'string');
valescogido=get(handles.popupmenu3,'value');
newnomest=char(listaestaciones(valescogido));
newlatest=char(get(handles.edit7,'string'));%Latitud de estación
newlonest=char(get(handles.edit8,'string'));%Longitud de estación
newaltest=char(get(handles.edit9,'string'));% Altura sobre el nivel del mar de estación
%Completo datos en arreglo para pasar a otro bloque.
datsisenc{1,15}=newnomest;%Nombre de estación
datsisenc{1,16}=newlatest;%Latitud de estación
datsisenc{1,17}=newlonest;%Longitud de estación
datsisenc{1,18}=newaltest;% Altura sobre el nivel del mar de estación
datsisenc{1,19}=pathyfile;%Direccion y Nombre de archivo leido
prilinarc=num2str(1);
ultlinarc=num2str(length(Y1));
%ultlinarc=char(get(handles.ultimalinea,'string'));
MPS=char(get(handles.edit5,'string'));
lisuniace=get(handles.UnidadAcel,'string');
valuniace=get(handles.UnidadAcel,'value');
unideace=char(lisuniace(valuniace));
facescace=num2str(1); 
datsisenc{1,20}=prilinarc;%Primera linea de archivo a leer
datsisenc{1,21}=ultlinarc;%Última línea de archivo a leer
datsisenc{1,22}=MPS; %Nro de Muestras por segundo
datsisenc{1,23}=unideace; %Unidad en que está la aceleración
datsisenc{1,24}=facescace;%Factor a escalar el acelerograma
numserie=get(handles.text15,'string');  %numero de serie del equipo
datsisenc{1,25}=numserie;%Número de serie del equipo
listacanal=get(handles.popupmenu5,'string');
poscanal1=get(handles.popupmenu5,'Value');
poscanal2=get(handles.popupmenu6,'Value');
poscanal3=get(handles.popupmenu7,'Value');
IDEst=char(get(handles.text12,'string'));
componente{1}=char(listacanal(poscanal1));
componente{2}=char(listacanal(poscanal2));
componente{3}=char(listacanal(poscanal3));
amortigua='5.0';
corrfil='Sin Corrección y Sin Filtro';
datsisenc{1,26}=char(componente(1));%Componente cana1-1
datsisenc{1,27}=char(componente(2));%Componente cana1-2
datsisenc{1,28}=char(componente(3));%Componente cana1-3
datsisenc{1,29}=amortigua;%Amortiguamiento del sistema para espectro, default 5%
datsisenc{1,30}=corrfil;%Corrección y/o filtro de la señal
datsisenc{1,32}=IDEst;%ID de la Estación
GrafAcelFil(datevesis);

cd (userpath);
set(handles.popupmenu2,'String','Eventos Encontrados');
set(handles.text15,'string','S/N');  %Numero de Serie de Equipo
set(handles.text12,'String','---');  %Nombre de Estación
set(handles.edit5,'String','S/V');  %Numero de Muestras por segundo
set(handles.FecHorABuscar,'String','---');  %Fecha y Hora a Buscar Encero
set(handles.FecHorArc,'String','ASIGNE NUEVO ARCHIVO EVT');  %Fecha Hora archivo Limpio
set(handles.UnidadAcel,'enable','off'); % Unidad de Aceleración
set(handles.edit5,'enable','off');      % Muestreo: Numero de datos por segundo
set(handles.popupmenu3,'Enable','off'); % Lista Estaciones
set(handles.popupmenu5,'Enable','off'); % Canal 1
set(handles.popupmenu6,'Enable','off'); % Canal 2
set(handles.popupmenu7,'Enable','off'); % Canal 3

clear;




% --- Executes during object creation, after setting all properties.
function figure1_CreateFcn(hObject, eventdata, handles)
% hObject    handle to figure1 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called


% --- Executes on button press in Salir.
function Salir_Callback(hObject, eventdata, handles)
global rutas
cd userpath;
close (gcbf);


% --- Botn Advertencia
function pushbutton8_Callback(hObject, eventdata, handles)
warndlg('Verificar o digitar fecha/Hora real del evento para la busqueda','Importante');


% --- Executes on selection change in popupmenu5.
function popupmenu5_Callback(hObject, eventdata, handles)
% hObject    handle to popupmenu5 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: contents = cellstr(get(hObject,'String')) returns popupmenu5 contents as cell array
%        contents{get(hObject,'Value')} returns selected item from popupmenu5


% --- Executes during object creation, after setting all properties.
function popupmenu5_CreateFcn(hObject, eventdata, handles)
% hObject    handle to popupmenu5 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: popupmenu controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end


% --- Executes on selection change in popupmenu6.
function popupmenu6_Callback(hObject, eventdata, handles)
% hObject    handle to popupmenu6 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: contents = cellstr(get(hObject,'String')) returns popupmenu6 contents as cell array
%        contents{get(hObject,'Value')} returns selected item from popupmenu6


% --- Executes during object creation, after setting all properties.
function popupmenu6_CreateFcn(hObject, eventdata, handles)
% hObject    handle to popupmenu6 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: popupmenu controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end


% --- Executes on selection change in popupmenu7.
function popupmenu7_Callback(hObject, eventdata, handles)
% hObject    handle to popupmenu7 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: contents = cellstr(get(hObject,'String')) returns popupmenu7 contents as cell array
%        contents{get(hObject,'Value')} returns selected item from popupmenu7


% --- Executes during object creation, after setting all properties.
function popupmenu7_CreateFcn(hObject, eventdata, handles)
% hObject    handle to popupmenu7 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: popupmenu controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function edit7_Callback(hObject, eventdata, handles)
% hObject    handle to edit7 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of edit7 as text
%        str2double(get(hObject,'String')) returns contents of edit7 as a double


% --- Executes during object creation, after setting all properties.
function edit7_CreateFcn(hObject, eventdata, handles)
% hObject    handle to edit7 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function edit8_Callback(hObject, eventdata, handles)
% hObject    handle to edit8 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of edit8 as text
%        str2double(get(hObject,'String')) returns contents of edit8 as a double


% --- Executes during object creation, after setting all properties.
function edit8_CreateFcn(hObject, eventdata, handles)
% hObject    handle to edit8 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function edit9_Callback(hObject, eventdata, handles)
% hObject    handle to edit9 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of edit9 as text
%        str2double(get(hObject,'String')) returns contents of edit9 as a double


% --- Executes during object creation, after setting all properties.
function edit9_CreateFcn(hObject, eventdata, handles)
% hObject    handle to edit9 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function edit10_Callback(hObject, eventdata, handles)
% hObject    handle to edit10 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of edit10 as text
%        str2double(get(hObject,'String')) returns contents of edit10 as a double


% --- Executes during object creation, after setting all properties.
function edit10_CreateFcn(hObject, eventdata, handles)
% hObject    handle to edit10 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end


%Para cambiar ubicación del Area de trabajo y nombre de archivo con
%información sísmica.
function pushbutton9_Callback(hObject, eventdata, handles)
[file2,path2] = uigetfile('*.xlsx');
  if file2==0
    msgbox('No seleccioneo ningún archivo','Mensaje');
  else
    set(handles.archivoXLSX,'string',fullfile(path2,file2));
    set(handles.archivoXLSX,'enable','on'); 
  end
  


% --------------------------------------------------------------------
function archivo_Callback(hObject, eventdata, handles)
% hObject    handle to archivo (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)


% --------------------------------------------------------------------
function abrirevtm_Callback(hObject, eventdata, handles)
AbrirEvt_Callback;
% hObject    handle to abrirevtm (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)


% --------------------------------------------------------------------
function abrirtxtm_Callback(hObject, eventdata, handles)
% hObject    handle to abrirtxtm (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)


% --- Executes on button press in pushbutton10.
function pushbutton10_Callback(hObject, eventdata, handles)
% Función que coloca datos de ubicación en blanco para hacer reporte
% Tambien lee datos de estaciones
% Abro Datos de Estaciones y acelerogramas
 global InformacionSismicaRSAS1 datsisenc
 filename2=char(get(handles.archivoXLSX,'string'));
 set(handles.text7,'Visible','on');
 %Importar datos de base de datos Archivo EXCEL - ESTACIONES
 [~, ~, InformacionSismicaRSAS1] = xlsread(filename2,'Estaciones-Acelerográficas','A2:L50');
 InformacionSismicaRSAS1(cellfun(@(x) ~isempty(x) && isnumeric(x) && isnan(x),InformacionSismicaRSAS1)) = {''};
 idx = cellfun(@ischar, InformacionSismicaRSAS1);
 InformacionSismicaRSAS1(idx) = cellfun(@(x) string(x), InformacionSismicaRSAS1(idx), 'UniformOutput', false);
 listaestaciones=InformacionSismicaRSAS1(:,2);
 % Clear temporary variables
 clearvars idx;
 set(handles.popupmenu3,'String',listaestaciones);
 
 fechorarchivo1=char(get(handles.FecHorABuscar,'string'));
 v1=num2str(fechorarchivo1);
 datevesis=v1;
 datpopup{1} = strcat(v1,' Lat:',' -',' Lon:',' -',' Prof:',' -',' Mag:',' -',' -',' Ub:',' -',' F:',' -');
 datsisenc{1,1}=v1;%indice
 datsisenc{1,2}=v1(1:4);%año
 datsisenc{1,3}=v1(5:6);%mes
 datsisenc{1,4}=v1(7:8);%dia
 datsisenc{1,5}=v1(9:10);%hora
 datsisenc{1,6}=v1(11:12);%min
 datsisenc{1,7}=v1(13:14);%seg
 datsisenc{1,8}=' - ';%Lat.
 datsisenc{1,9}=' - ';%Long.
 datsisenc{1,10}=' - ';%Prof.
 datsisenc{1,11}=' - ';%Magn.
 datsisenc{1,12}=' - ';%Unid Magn.
 datsisenc{1,13}=' - ';%Fuente
 datsisenc{1,14}=' - ';%Ubicacion
 set(handles.popupmenu2,'String',datpopup); 
 set(handles.pushbutton5,'Enable','on');
 set(handles.text7,'String','Genere archivos si desea hacer un reporte');
 set(handles.text7,'FontSize',8);
 set(handles.pushbutton5,'Enable','on');
 
function axes2_CreateFcn(hObject, eventdata, handles)
