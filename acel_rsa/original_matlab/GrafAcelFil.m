function varargout = GrafAcelFil(varargin)
% GRAFACELFIL MATLAB code for GrafAcelFil.fig
%      GRAFACELFIL, by itself, creates a new GRAFACELFIL or raises the existing
%      singleton*.
%
%      H = GRAFACELFIL returns the handle to a new GRAFACELFIL or the handle to
%      the existing singleton*.
%
%      GRAFACELFIL('CALLBACK',hObject,eventData,handles,...) calls the local
%      function named CALLBACK in GRAFACELFIL.M with the given input arguments.
%
%      GRAFACELFIL('Property','Value',...) creates a new GRAFACELFIL or raises the
%      existing singleton*.  Starting from the left, property value pairs are
%      applied to the GUI before GrafAcelFil_OpeningFcn gets called.  An
%      unrecognized property name or invalid value makes property application
%      stop.  All inputs are passed to GrafAcelFil_OpeningFcn via varargin.
%
%      *See GUI Options on GUIDE's Tools menu.  Choose "GUI allows only one
%      instance to run (singleton)".
%
% See also: GUIDE, GUIDATA, GUIHANDLES

% Edit the above text to modify the response to help GrafAcelFil

% Last Modified by GUIDE v2.5 19-Oct-2023 17:34:07

% Begin initialization code - DO NOT EDIT
gui_Singleton = 1;
gui_State = struct('gui_Name',       mfilename, ...
                   'gui_Singleton',  gui_Singleton, ...
                   'gui_OpeningFcn', @GrafAcelFil_OpeningFcn, ...
                   'gui_OutputFcn',  @GrafAcelFil_OutputFcn, ...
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


% --- Executes just before GrafAcelFil is made visible.
function GrafAcelFil_OpeningFcn(hObject, eventdata, handles, varargin)
global datsisenc dirtra path1
global nuevonom NMS datevesis uniacel nomest numcanal X Y Y1 Y2 Y3 Ydef Vdef Ddef
Ydef=double.empty;
Vdef=double.empty;
Ddef=double.empty;
numcanal='Canal 1';
pathyfile=char(datsisenc(1,19));
[path2,name1,ext1] = fileparts(pathyfile)
set(handles.pushbutton1,'enable','on');
uniacel=char(datsisenc(1,23));
nomest=char(datsisenc(1,15));
NMS=datsisenc(1,22);
name1=char(name1);

if isequal(datevesis,name1)
   % msgbox('Sin seleccionar archivo','Mensaje');
    %Sismo sin identificar
    set(handles.text9,'string',datevesis);
    set(handles.popupmenu1,'enable','on');
 else
    datevesis=char(varargin(1));
    nuevonom = datevesis(1:12);
    set(handles.text9,'string',datevesis);
    set(handles.eEstacion,'string',nomest);
    set(handles.eMPS,'string',char(NMS));
end    
if isequal(ext1,'.evt') 
        % Proceso para ARCHIVOS EVT
      listacom{1}=char(datsisenc(1,26));
      listacom{2}=char(datsisenc(1,27));
      listacom{3}=char(datsisenc(1,28));
      set(handles.popupmenu2,'string',listacom);
      %Acceso a carpeta para leer información
      command = ['CD ' path2];
      status = system(command);
      nomarchC1= [nuevonom '.1g1'];   %1mg
      nomarchC2= [nuevonom '.2g2'];   %2mg
      nomarchC3= [nuevonom '.3g3'];   %3mg
      nomarchenc= [nuevonom '.SHG'];
      cd
      folder=cd([path2]);
      if strcmp(folder,cd)==1
      else
          folder=cd([path2]);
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
      fila3=char(encabezado(3));
      fila4=char(encabezado(4));
      cini=strfind(fila3,'ID: ');
      cfin=strfind(fila3,',');
      nomestevt=fila3(cini+4:cfin-1);
      NMS=str2num(fila4(end-3:end));
      Y1 = load (nomarchC1);
      Y2 = load (nomarchC2);
      Y3 = load (nomarchC3); 
    %Regreso a la carpeta de trabajo
      command = ['CD ' dirtra];
      status = system(command);
      %Continuo procesando información
      NDD = length(Y1);
      set(handles.edit4,'string',NDD);
      inidom = 0;
      findom = NDD/NMS;
      deltat= 1/NMS;
      X= 0:deltat:findom-deltat;
      Y1=Y1';
      Y2=Y2';
      Y3=Y3';
      Y=Y1;
      Sismo(:,1)=X; %Tiempo
      Sismo(:,2)=Y; %Aceleración
      %Sismo=   matriz(nx2)=[T A], donde A es la aceleracion del evento
      TV=IntegralNumerica(Sismo); %[T Velocidad]
      TD=IntegralNumerica(TV); %[T Desplazamiento]
      Ydef=Y;
      Vdef=TV(:,2)';
      Ddef=TD(:,2)';
      GraficarAcelVelDes (datevesis,uniacel,nomest,X,Ydef,Vdef,Ddef, handles);
      GraficarEspectros (uniacel,X,Ydef, handles);
    else
        %PROCESO PARA ARCHIVOS DE TEXTO (CUALQUIER EXTENSIÓN
      prilinarc=str2num(datsisenc{1,20});%Primera linea de archivo a leer
      ultlinarc=str2num(datsisenc{1,21});%Última línea de archivo a leer
      NMS=str2num(datsisenc{1,22}); %Nro de Muestras por segundo
      unideace=datsisenc{1,23}; %Unidad en que está la aceleración
      facescace=str2num(datsisenc{1,24});
      NDD = length(Y1);
      set(handles.edit4,'string',NDD);
      inidom = 0;
      findom = NDD/NMS;
      deltat= 1/NMS;
      X= 0:deltat:findom-deltat;
      Y1=Y1';
      Y=Y1;
      Sismo(:,1)=X; %Tiempo
      Sismo(:,2)=Y; %Aceleración
      %Sismo=   matriz(nx2)=[T A], donde A es la aceleracion del evento
      TV=IntegralNumerica(Sismo); %[T Velocidad]
      TD=IntegralNumerica(TV); %[T Desplazamiento]
      Ydef=Y;
      Vdef=TV(:,2)';
      Ddef=TD(:,2)';
      GraficarAcelVelDes (datevesis,uniacel,nomest,X,Ydef,Vdef,Ddef, handles);
      GraficarEspectros (uniacel,X,Ydef, handles);
end  
 
 
% --- Outputs from this function are returned to the command line.
function varargout = GrafAcelFil_OutputFcn(hObject, eventdata, handles) 
% varargout  cell array for returning output args (see VARARGOUT);
% hObject    handle to figure
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Get default command line output from handles structure
%varargout{1} = handles.output;


% --- Executes on selection change in popupmenu1.CAMBIO DE CANAL
function popupmenu1_Callback(hObject, eventdata, handles)
 global NMS datevesis uniacel nomest numcanal X Y Y1 Y2 Y3 Ydef Vdef Ddef
 canales=get(handles.popupmenu1,'string');
 pos1=get(handles.popupmenu1,'Value');
 NDD = length(Y1);
 inidom = 0;
 findom = NDD/NMS;
 deltat= 1/NMS;
 X= 0:deltat:findom-deltat;
 switch pos1
     case 1
         Y=Y1;
         numcanal='Canal 1';
     case 2
         Y=Y2;
         numcanal='Canal 2';
     case 3
         Y=Y3;
         numcanal='Canal 3';
     otherwise
         msgbox('elija un canal','Mensaje')
 end
 set(handles.popupmenu2,'Value',pos1);
 set(handles.checkbox1,'Value',0);
 set(handles.checkbox2,'Value',0);
 set(handles.checkbox3,'Value',0);
 Sismo(:,1)=X; %Tiempo
 Sismo(:,2)=Y; %Aceleración
 %Sismo=   matriz(nx2)=[T A], donde A es la aceleracion del evento
 TV=IntegralNumerica(Sismo); %[T Velocidad]
 TD=IntegralNumerica(TV); %[T Desplazamiento]
 Ydef=Y;
 Vdef=TV(:,2)';
 Ddef=TD(:,2)';
 GraficarAcelVelDes (datevesis,uniacel,nomest,X,Ydef,Vdef,Ddef, handles);
 GraficarEspectros (uniacel,X,Ydef, handles);
 
  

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


% --- Executes on button press in checkbox1.
function checkbox1_Callback(hObject, eventdata, handles)
% hObject    handle to checkbox1 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hint: get(hObject,'Value') returns toggle state of checkbox1


% --- Executes on button press in checkbox2.
function checkbox2_Callback(hObject, eventdata, handles)
% hObject    handle to checkbox2 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hint: get(hObject,'Value') returns toggle state of checkbox2


% --- Executes on button press in checkbox3.
function checkbox3_Callback(hObject, eventdata, handles)
% hObject    handle to checkbox3 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hint: get(hObject,'Value') returns toggle state of checkbox3


% --- Executes on button press in pushbutton1.
function pushbutton1_Callback(hObject, eventdata, handles)
global datevesis uniacel nomest X Y Ydef Vdef Ddef corrfil
YG=double.empty;
Yf=double.empty;
Sismo(:,1)=X; %Tiempo
Sismo(:,2)=Y; %Aceleración limpio
corrfil='';
 valcorrLB=get(handles.checkbox1,'Value');
 valaplfil=get(handles.checkbox2,'Value');
 valmosgra=get(handles.checkbox3,'Value');
 if valcorrLB==1
     codsel=get(handles.uibuttongroup2,'selectedObject');
     tipocorrLB= get(codsel,'String');
     switch tipocorrLB
         case 'Constante'
             [YcLB,VcLB,DcLB]= corregirlineabasecons(Sismo);
             YG=YcLB(:,2)';
             VG=VcLB(:,2)';
             DG=DcLB(:,2)';
             corrfil='Corrección de Linea Base por const.';
         case 'General'
             [T,YcLB,VcLB,DcLB] = Correccion(Sismo);
             YG=YcLB';
             VG=VcLB';
             DG=DcLB';
             corrfil='Corrección por método para señal sísmica';
     end
 else
      TV=IntegralNumerica(Sismo); %[T Velocidad]
      TD=IntegralNumerica(TV); %[T Desplazamiento]
      Ydef=Y;
      Vdef=TV(:,2)';
      Ddef=TD(:,2)';
      YG=Ydef;
      VG=Vdef;
      DG=Ddef;
     corrfil='Sin correccion de Linea Base';
 end
 Sismo(:,2)=YG'; %Asigno aceleración corregida o no.
 if valaplfil==1
     codsel=get(handles.uibgTipoFiltro,'selectedObject');
     tipdefil= get(codsel,'String');
     switch tipdefil
         case 'Butterworth'
             codsel2=get(handles.uibgConfFiltro,'selectedObject');
             confil= get(codsel2,'String'); %Configuracion de filtro
             N=str2num(get(handles.edit1,'string'));
             finf=str2num(get(handles.edit2,'string'));
             fsup=str2num(get(handles.edit3,'string'));
             [t,Yfil,Vfil,Dfil ]=FiltroButterworth(Sismo,N,finf,fsup,confil);
             Yf = Yfil';
             Vf = Vfil';
             Df = Dfil';
             textfil = sprintf(' Filtro Butterworth Orden %1d de %4.2f a %05.2f Hz',N,finf,fsup);
             corrfil=[corrfil,textfil];
         case 'Chebyshev'
             %Por programar
             msgbox('Chebyshev en proceso de programación','Mensaje');
             corrfil=[corrfil,' Filtro Chebyshev'];
         case 'Bessel'
             %Por programar
             msgbox('Bessel en proceso de programación','Mensaje');
             corrfil=[corrfil,' Filtro Bessel'];
     end
   else
     corrfil=[corrfil,'Sin Filtro'];
 end
 if isempty(Yf)
     Ydef=YG;
     Vdef=VG;
     Ddef=DG;
   else
     Ydef=Yf;
     Vdef=Vf;
     Ddef=Df;
 end
 GraficarAcelVelDes (datevesis,uniacel,nomest,X,Ydef,Vdef,Ddef, handles);
 GraficarEspectros (uniacel,X,Ydef, handles);
 if valmosgra==1
     TV=IntegralNumerica(Sismo); %[T Velocidad]
     TD=IntegralNumerica(TV); %[T Desplazamiento]
     V=TV(:,2)';
     D=TD(:,2)';
     axes(handles.axes1);
     hold on;
     plot(X,Y,'c');
     hold off;
     axes(handles.axes2);
     hold on;
     plot(X,V,'c');
     hold off;
     axes(handles.axes3);
     hold on;
     plot(X,D,'c');
     hold off;
 end    
 
 


function edit1_Callback(hObject, eventdata, handles)
% hObject    handle to edit1 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of edit1 as text
%        str2double(get(hObject,'String')) returns contents of edit1 as a double


% --- Executes during object creation, after setting all properties.
function edit1_CreateFcn(hObject, eventdata, handles)
% hObject    handle to edit1 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function edit2_Callback(hObject, eventdata, handles)
% hObject    handle to edit2 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of edit2 as text
%        str2double(get(hObject,'String')) returns contents of edit2 as a double


% --- Executes during object creation, after setting all properties.
function edit2_CreateFcn(hObject, eventdata, handles)
% hObject    handle to edit2 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function edit3_Callback(hObject, eventdata, handles)
% hObject    handle to edit3 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of edit3 as text
%        str2double(get(hObject,'String')) returns contents of edit3 as a double


% --- Executes during object creation, after setting all properties.
function edit3_CreateFcn(hObject, eventdata, handles)
% hObject    handle to edit3 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end


% --- Executes on button press in pushbutton2.
function pushbutton2_Callback(hObject, eventdata, handles)
global dirtra
% hObject    handle to pushbutton2 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)
command = ['CD ' dirtra];
status = system(command);
close GrafAcelFil
%close (gcbf);
function figure1_CreateFcn(hObject, eventdata, handles)

function [Acorreg,Vcorreg,Dcorreg] = corregirlineabasecons(Acel)
n=size(Acel,1);
Acorreg(:,1)=Acel(:,1); %Tiempo
dt=Acel(2,1)-Acel(1,1);
promedio=mean(Acel(:,2));
for i=1:n
   Acorreg(i,2)=Acel(i,2)-promedio;
end
Vcorreg=IntegralNumerica(Acorreg); %[T Velocidad corregida]
Dcorreg=IntegralNumerica(Vcorreg);  %[T Desplazamiento corregida]



% --- Executes on button press in radiobutton16.
function radiobutton16_Callback(hObject, eventdata, handles)
% hObject    handle to radiobutton16 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hint: get(hObject,'Value') returns toggle state of radiobutton16


% --- Executes on button press in radiobutton17.
function radiobutton17_Callback(hObject, eventdata, handles)
% hObject    handle to radiobutton17 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hint: get(hObject,'Value') returns toggle state of radiobutton17


% --- Executes on button press in radiobutton18.
function radiobutton18_Callback(hObject, eventdata, handles)
% hObject    handle to radiobutton18 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hint: get(hObject,'Value') returns toggle state of radiobutton18



function edit4_Callback(hObject, eventdata, handles)
% hObject    handle to edit4 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of edit4 as text
%        str2double(get(hObject,'String')) returns contents of edit4 as a double


% --- Executes during object creation, after setting all properties.
function edit4_CreateFcn(hObject, eventdata, handles)
% hObject    handle to edit4 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end


% --- Función para Graficas de espectros
function GraficarEspectros(uniacel,X,Y, handles)
global Tdef Sadef fr f E
 Ye = Y;
 Sismo(:,1)=X; %Tiempo
 Sismo(:,2)=Ye; %Aceleración
 [f,E] = EspFourier(Sismo);
 axes(handles.grafourier);
 semilogx(f,E)
 xlim([0.1 100])
 grid on;
 title('Espectro de Fourier');
 xlabel('frecuencia (Hz.)','FontSize',7);
 ylabel('Amplitud de fourier','FontSize',7);
 set(handles.grafourier,'FontSize',8);
 dt=X(2)-X(1);
 Tmin=0.05;
 Tmax=3;
 damp=5;
 damp=str2num(get(handles.eDamp,'string'));
 damp=damp/100;
 [T,Spa,Spv,Sd,Sa,Sv]=response_spectra(Ye,dt,damp,Tmin,Tmax);
 ze=length(T);
% SE ADICIONA ACEL. MAX PARA T=0;
 Samax1=max(max(Ye),abs(min(Ye)));
 Sadef(1)=Samax1;
 Tdef(1)=0;
 fr(1)=3333;
 for ind=2:ze+1
   Sadef(ind)=Spa(ind-1);
   Tdef(ind)=T(ind-1);
   fr(ind)=1/T(ind-1);
 end
 fr=fr';
 Sadef=Sadef';
 Tdef=Tdef';
 axes(handles.Espectrof);
 plot(fr,Sadef)
 xlim([0 33])
 grid on;
 title('Espectro de Respuesta (frecuencias)');
 xlabel('frecuencia (Hz.)','FontSize',7);
 ylabel('Aceleración Max (cm/seg²)','FontSize',7);
 set(handles.Espectrof,'FontSize',8);
 axes(handles.EspectroT);
 plot(Tdef,Sadef);
 grid on;
 title('Espectro de Respuesta (períodos)');
 xlabel('Período-T (seg.)','FontSize',7);
 ylabel('Aceleración Max (cm/seg²)','FontSize',7);
 set(handles.EspectroT,'FontSize',8);
 set(handles.pushbutton5,'Enable','on');
 set(handles.pushbutton6,'Enable','on');
 
 
 
function eDamp_Callback(hObject, eventdata, handles)
% hObject    handle to eDamp (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of eDamp as text
%        str2double(get(hObject,'String')) returns contents of eDamp as a double


% --- Executes during object creation, after setting all properties.
function eDamp_CreateFcn(hObject, eventdata, handles)
% hObject    handle to eDamp (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end

function GraficarAcelVelDes (datevesis,uniacel,nomest,X,Y,V,D, handles)
%Defino Unidades
 if uniacel=='cm/seg²'
     univel='cm/seg';
     unides='cm';
 else
     if uniacel=='m/seg²'||uniacel=='g'
         univel='m/seg';
         unides='m';
     else
         MSGBOX('Verificar Unidades','Advertencia');
         univel='No definido';
         unides='No definido';
     end
 end   
 axes(handles.axes1);
 plot(X,Y);
 grid on;
 title(['Sismo ' datevesis ', ' nomest ]);
 xlabel('tiempo seg.','FontSize',8);
 ylabel(['Aceleración ' uniacel],'FontSize',8);
 set(handles.axes1,'FontSize',8);
 
 axes(handles.axes2);
 plot(X,V);
 grid on;
 xlabel('tiempo seg.','FontSize',8);
 ylabel(['Velocidad ' univel],'FontSize',8);
 set(handles.axes2,'FontSize',8);
 axes(handles.axes3);
 plot(X,D);
 grid on;
 xlabel('tiempo seg.','FontSize',8);
 ylabel(['Desplazamiento ' unides],'FontSize',8);
 set(handles.axes3,'FontSize',8);
 
 


% --- Executes on button press in pushbutton5.
function pushbutton5_Callback(hObject, eventdata, handles)
% Llama función para hacer Vista Preliminar
global datsisenc numcanal X Ydef Vdef Ddef f E fr Sadef Tdef 
global corrfil dirtra
amortigua=get(handles.eDamp,'string');
listacomponentes=get(handles.popupmenu2,'string');
valcompon=get(handles.popupmenu2,'value');
numcanal=listacomponentes(valcompon);
datsisenc{1,26}=char(numcanal);
datsisenc{1,29}=amortigua;
datsisenc{1,30}=corrfil;
datsisenc{1,31}='0';
ReporteAcel;
uiwait
command = ['CD ' dirtra];
status = system(command);



% --- Executes on selection change in popupmenu2.
function popupmenu2_Callback(hObject, eventdata, handles)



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


% --- Executes on button press in pushbutton6.
function pushbutton6_Callback(hObject, eventdata, handles)
% Llama función para Imrpimir y Gravar datos
global datsisenc numcanal X Ydef Vdef Ddef f E fr Sadef Tdef 
global corrfil dirtra path1

amortigua=get(handles.eDamp,'string');
listacomponentes=get(handles.popupmenu2,'string');
valcompon=get(handles.popupmenu2,'value');
numcanal=listacomponentes(valcompon);
datsisenc{1,26}=char(numcanal);
datsisenc{1,29}=amortigua;
datsisenc{1,30}=corrfil;
datsisenc{1,31}='1';
%datsisenc{1,33}=char(dirtra);%Dirección de carpeta de trabajo
ReporteAcel;
command = ['CD ' dirtra];%
status = system(command);


% --- Executes on button press in AbrirOtro.
function AbrirOtro_Callback(hObject, eventdata, handles)
%PARA ABRIR OTRO ARCHIVO DE DATOS DE TEXTO, PARA EL REPORTE SE MANTIENE LOS
%DATOS DE CONFIGURACIÓN DEL PRIMER ARCHIVO QUE SE ABRIÓ.
global datevesis X Y Y1 datsisenc 
uniacel=char(datsisenc(1,23));
nomest=char(datsisenc(1,15));
[file,path] = uigetfile('*.*');
contenidoarc=load(file);
Y1=contenidoarc;
Y1=Y1';
Y=Y1;
Sismo(:,1)=X; %Tiempo
Sismo(:,2)=Y; %Aceleración
%Sismo=   matriz(nx2)=[T A], donde A es la aceleracion del evento
TV=IntegralNumerica(Sismo); %[T Velocidad]
TD=IntegralNumerica(TV); %[T Desplazamiento]
Ydef=Y;
Vdef=TV(:,2)';
Ddef=TD(:,2)';
GraficarAcelVelDes (datevesis,uniacel,nomest,X,Ydef,Vdef,Ddef, handles);
GraficarEspectros (uniacel,X,Ydef, handles);


% --- Executes on key press with focus on pushbutton6 and none of its controls.
function pushbutton6_KeyPressFcn(hObject, eventdata, handles)
% hObject    handle to pushbutton6 (see GCBO)
% eventdata  structure with the following fields (see MATLAB.UI.CONTROL.UICONTROL)
%	Key: name of the key that was pressed, in lower case
%	Character: character interpretation of the key(s) that was pressed
%	Modifier: name(s) of the modifier key(s) (i.e., control, shift) pressed
% handles    structure with handles and user data (see GUIDATA)
