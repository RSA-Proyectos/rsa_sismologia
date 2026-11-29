function varargout = ReporteAcel(varargin)
% REPORTEACEL MATLAB code for ReporteAcel.fig
%      REPORTEACEL, by itself, creates a new REPORTEACEL or raises the existing
%      singleton*.
%
%      H = REPORTEACEL returns the handle to a new REPORTEACEL or the handle to
%      the existing singleton*.
%
%      REPORTEACEL('CALLBACK',hObject,eventData,handles,...) calls the local
%      function named CALLBACK in REPORTEACEL.M with the given input arguments.
%
%      REPORTEACEL('Property','Value',...) creates a new REPORTEACEL or raises the
%      existing singleton*.  Starting from the left, property value pairs are
%      applied to the GUI before ReporteAcel_OpeningFcn gets called.  An
%      unrecognized property name or invalid value makes property application
%      stop.  All inputs are passed to ReporteAcel_OpeningFcn via varargin.
%
%      *See GUI Options on GUIDE's Tools menu.  Choose "GUI allows only one
%      instance to run (singleton)".
%
% See also: GUIDE, GUIDATA, GUIHANDLES

% Edit the above text to modify the response to help ReporteAcel

% Last Modified by GUIDE v2.5 27-Nov-2019 12:23:04

% Begin initialization code - DO NOT EDIT
gui_Singleton = 1;
gui_State = struct('gui_Name',       mfilename, ...
                   'gui_Singleton',  gui_Singleton, ...
                   'gui_OpeningFcn', @ReporteAcel_OpeningFcn, ...
                   'gui_OutputFcn',  @ReporteAcel_OutputFcn, ...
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


% --- Executes just before ReporteAcel is made visible.
function ReporteAcel_OpeningFcn(hObject, eventdata, handles, varargin)
global X Ydef Vdef Ddef f E fr Sadef Tdef datsisenc path1
% This function has no output args, see OutputFcn.
% hObject    handle to figure
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)
% varargin   command line arguments to ReporteAcel (see VARARGIN)
imlogoudc=imread('LogoUdeC-H.jpg');
axes(handles.LogoUdeC);
imshow(imlogoudc);
imlogorsa=imread('LogoRSA.jpg');
axes(handles.LogoRSA);
imshow(imlogorsa);
if isempty(datsisenc)
    msgbox('Información Incompleta','Mensaje');
    close ReporteAcel;
else
    ind2=1;
    v1=str2num(datsisenc{1,1});%indice
    v2=str2num(datsisenc{1,2});%año
    v3=str2num(datsisenc{1,3});%mes
    v4=str2num(datsisenc{1,4});%dia
    v5=str2num(datsisenc{1,5});%hora
    v6=str2num(datsisenc{1,6});%min
    v7=str2num(datsisenc{1,7});%seg
    v8=str2num(datsisenc{1,8});%Lat.
    v9=str2num(datsisenc{1,9});%Long.
    v10=str2num(datsisenc{1,10});%Prof.
    v11=str2num(datsisenc{1,11});%Magn.
    v12=datsisenc{1,12};%Unid Magn.
    v13=datsisenc{1,13};%Fuente
    v14=datsisenc{1,14};%Ubicacion
    nomest=datsisenc{1,15};%Nombre de estación
    latest=str2num(datsisenc{1,16});
    longest=str2num(datsisenc{1,17});
    altest=str2num(datsisenc{1,18});
    pathyfile=datsisenc{1,19};         %Ubicación y Nombre de archivo procesado
    lineaini=str2num(datsisenc{1,20}); % Primera linea de dato Acel
    lineafin=str2num(datsisenc{1,21}); % Última linea de dato Acel
    NMS=str2num(datsisenc{1,22});      %numero de muestras por segundo
    uniacel=datsisenc{1,23};           %Unidad de Aceleración
    facesc=str2num(datsisenc{1,24});   %Factor de escala de acelerograma
    numcanal=datsisenc{1,26};
    amortigua=datsisenc{1,29};
    corrfil=datsisenc{1,30};
    nddda=lineafin-lineaini+1;
    banimpgra=datsisenc{1,31}; %Bandera aviso si imprime y grava o solo es vista preliminar
    IDEst=datsisenc{1,32}; %ID de la Estación
    [pathaux,name1,ext1]=fileparts(pathyfile);
     
    set(handles.titulo4,'string',['Estación: ',nomest]);%recuperar datos de estacion
    latestcha=sprintf('%.4f',latest);
    longestcha=sprintf('%.4f',longest);
    altestcha=num2str(altest);
    set(handles.titulo14,'string',['Ubicación Lat.: ',latestcha,'°']);
    set(handles.titulo15,'string',['Long.: ',longestcha,'°']);
    set(handles.titulo16,'string',['Alt.(msnm): ',altestcha]);
    nomarchrep=[sprintf('%04d-%02d%02d%02d%02d',v2,v3,v4,v5,v6),'-',IDEst,'-',numcanal];
    set(handles.titulo17,'string',['Archivo: ',nomarchrep]);
    set(handles.titulo,'string',['Hoja: ',numcanal]);
    set(handles.titulo5,'string',['Componente: ',numcanal]);
    set(handles.titulo19,'string',['Factor de Amortiguamiento:  ',amortigua,'%']);
    
    fechasismo = sprintf('%4d/%02d/%02d',v2,v3,v4);
    horsis = sprintf('%02d:%02d:%05.2f',v5,v6,v7);
    ubicasismo= sprintf('%6.4f  %6.4f    %6.2f         %3.1f%5s   -%6s -', v8,v9,v10,v11,v12,v13);
    lugarsismo= sprintf('%30s',v14);
    set(handles.fechasis,'string',fechasismo);
    set(handles.horasis,'string',horsis);
    set(handles.ubicacionsis,'string',ubicasismo);
    set(handles.lugarsis,'string',['Lugar: ',lugarsismo]);
    
    %Revisar Ecuación
    if isnumeric(latest)
      disepi = (((latest-v8)*110.60).^2+((longest-v9)*111.32).^2).^0.5;
      set(handles.titulo20,'string',['Distancia Epicentral: ',sprintf('%5.2f',disepi),' km.']);
    else
      set(handles.titulo20,'string',['Distancia Epicentral: No Aplica']);  
    end   
    set(handles.titulo21,'string',['Corrección y Filtrado: ',sprintf('%30s',char(corrfil))]);
    acelmax= max(max(Ydef),abs(min(Ydef)));
    velmax= max(max(Vdef),abs(min(Vdef)));
    desmax=max(max(Ddef),abs(min(Ddef)));
    set(handles.titulo26,'string',uniacel);
    set(handles.titulo28,'string',sprintf('%7.3f %7s',acelmax,uniacel));
    %Defino Unidades
    if uniacel == 'cm/seg²'
         univel='cm/seg';
         unides='cm';
         acelmaxeng=acelmax*0.0010197162129779;
    else
         if uniacel=='m/seg²'||uniacel=='g'
             univel='m/seg';
             unides='m';
             acelmaxeng=acelmax*0.10197162129779;
         else
             MSGBOX('Verificar Unidades','Advertencia');
             univel='No definido';
             unides='No definido';
         end
    end
    set(handles.titulo29,'string',sprintf(' = %7.4f g.',acelmaxeng));
    set(handles.titulo31,'string',univel);
    set(handles.titulo33,'string',sprintf(' = %7.3f %7s',velmax,univel));
    set(handles.titulo35,'string',unides);
    set(handles.titulo37,'string',sprintf(' = %7.4f %7s',desmax,unides));
    %grafico aceleración velocidad y desplazamiento
    axes(handles.Aceleracion);
    plot(X,Ydef);
    grid on;
    %title(['Sismo ' datevesis ', ' nomest ]);
    xlabel('tiempo seg.','FontSize',8);
    ylabel(['Aceleración ' uniacel],'FontSize',8);
    set(handles.Aceleracion,'FontSize',8);
 
    axes(handles.Velocidad);
    plot(X,Vdef);
    grid on;
    xlabel('tiempo seg.','FontSize',8);
    ylabel(['Velocidad ' univel],'FontSize',8);
    set(handles.Velocidad,'FontSize',8);
 
    axes(handles.Desplazamiento);
    plot(X,Ddef);
    grid on;
    xlabel('tiempo seg.','FontSize',8);
    ylabel(['Desplazamiento ' unides],'FontSize',8);
    set(handles.Desplazamiento,'FontSize',8);
    
    %Grafica de Espectros
    axes(handles.espectroat);
    plot(Tdef,Sadef);
    grid on;
    %title('Espectro de Respuesta (períodos)');
    xlabel('Período-T (seg.)','FontSize',7);
    ylabel(['Aceleración Max (',uniacel,')'],'FontSize',7);
    set(handles.espectroat,'FontSize',8);
 
    axes(handles.espectroaf);
    plot(fr,Sadef);
    xlim([0 33])
    grid on;
    %title('Espectro de Respuesta (frecuencias)');
    xlabel('frecuencia (Hz.)','FontSize',7);
    ylabel(['Aceleración Max (',uniacel,')'],'FontSize',7);
    set(handles.espectroaf,'FontSize',8);
    
    E=E*981; %multiplicado por gravedad Verificar unidades cm/seg2
    axes(handles.espectrofourier);
    semilogx(f,E);
    xlim([0.5 50])
    grid on;
    title('Espectro de Fourier');
    xlabel('frecuencia (Hz.)','FontSize',7);
    ylabel('Amplitud de fourier','FontSize',7);
    set(handles.espectrofourier,'FontSize',8);
    if banimpgra=='1'
        fig = handles.figure1;
        set(fig,'PaperPositionMode','auto')
        set(fig,'PaperUnits','centimeters')
        set(fig,'PaperSize',[29.7 21])
        set(fig,'PaperOrientation','landscape')
        set(fig,'Renderer','opengl')
        if isempty(path1)
          print(fig,[nomarchrep '.pdf'],'-dpdf','-r0','-fillpage')
        else
          print(fig,[path1 nomarchrep '.pdf'],'-dpdf','-r0','-fillpage')        
        end  
        %preparo información para guardar acelerograma
        nomarchAcel= [nomarchrep '-Acel'];
        ACEL=Ydef';
        NDD=length(ACEL);
        if isempty(path1)
          fileID = fopen([nomarchAcel '.txt'],'w');
        else
          fileID = fopen([path1 nomarchAcel '.txt'],'w');
        end
        for i=1:NDD   
          fprintf(fileID,'%5.5f\r\n',ACEL(i));
        end   
        fclose(fileID);
                
        %Guardado de Espectro de Acel en frecuencias  fr,Sadef
      
        % nomarchSavsFr= [nomarchrep '-SaFr'];
       % zdv=length(Sadef);
       % if isempty(path1)
       %   fileID2 = fopen([nomarchSavsFr '.txt'],'w');
       % else
       %   fileID2 = fopen([path1 nomarchSavsFr '.txt'],'w');
       % end
       % for i=1:zdv   
       %  fprintf(fileID2,'%2.3f     %4.6f\r\n',fr(i),Sadef(i));
       % end   
       % fclose(fileID2);
                
        %guardado de Transformada de fourier
       
       % nomarchFour= [nomarchrep '-TdF'];
       % zdv=length(E);
       % if isempty(path1)
       %   fileID3 = fopen([nomarchFour '.txt'],'w');
       % else
       %   fileID3 = fopen([path1 nomarchFour '.txt'],'w');
       % end  
       % for i=1:zdv   
       %   fprintf(fileID3,'%2.3f     %4.6f\r\n',f(i),E(i));
       % end   
       % fclose(fileID3);
 
        %guardado de Velocidad
        
       % nomarchVelo= [nomarchrep '-Velo'];
       % VELO=Vdef';
       % NDD=length(VELO);
       % if isempty(path1)
       %   fileID4 = fopen([nomarchVelo '.txt'],'w');
       % else
       %   fileID4 = fopen([path1 nomarchVelo '.txt'],'w');
       % end
       % for i=1:NDD   
       %   fprintf(fileID4,'%5.5f\r\n',VELO(i));
       % end   
       % fclose(fileID4);
        
        %guardado de Desplazamiento
        
       % nomarchDesp= [nomarchrep '-Desp'];
       % DESP=Ddef';
       % NDD=length(DESP);
       % if isempty(path1)
       %   fileID5 = fopen([nomarchDesp '.txt'],'w');
       % else
       %   fileID5 = fopen([path1 nomarchDesp '.txt'],'w');
       % end
       % for i=1:NDD   
       %   fprintf(fileID5,'%5.5f\r\n',DESP(i));
       % end   
       % fclose(fileID5);
        
        
    end
end 
% Choose default command line output for ReporteAcel
handles.output = hObject;

% Update handles structure
guidata(hObject, handles);

% UIWAIT makes ReporteAcel wait for user response (see UIRESUME)
% uiwait(handles.figure1);


% --- Outputs from this function are returned to the command line.
function varargout = ReporteAcel_OutputFcn(hObject, eventdata, handles) 
% varargout  cell array for returning output args (see VARARGOUT);
% hObject    handle to figure
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Get default command line output from handles structure
varargout{1} = handles.output;


% --- Executes on selection change in popupmenu1.
function popupmenu1_Callback(hObject, eventdata, handles)
% hObject    handle to popupmenu1 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: contents = cellstr(get(hObject,'String')) returns popupmenu1 contents as cell array
%        contents{get(hObject,'Value')} returns selected item from popupmenu1


% --- Executes during object creation, after setting all properties.
function popupmenu1_CreateFcn(hObject, eventdata, handles)
% hObject    handle to popupmenu1 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: popupmenu controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end


% --- Executes on mouse press over figure background, over a disabled or
% --- inactive control, or over an axes background.
function figure1_WindowButtonUpFcn(hObject, eventdata, handles)
fig = handles.figure1;
set(fig,'PaperPositionMode','auto')
set(fig,'PaperUnits','centimeters')
set(fig,'PaperSize',[29.7 21])
set(fig,'PaperOrientation','landscape')
set(fig,'Renderer','opengl')
%print(fig,'MySavedPlot','-dpdf','-r0','-fillpage')
