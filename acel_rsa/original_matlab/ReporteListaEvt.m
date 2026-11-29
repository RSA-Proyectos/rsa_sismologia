function varargout = ReporteListaEvt(varargin)
% REPORTELISTAEVT MATLAB code for ReporteListaEvt.fig
%      REPORTELISTAEVT, by itself, creates a new REPORTELISTAEVT or raises the existing
%      singleton*.
%
%      H = REPORTELISTAEVT returns the handle to a new REPORTELISTAEVT or the handle to
%      the existing singleton*.
%
%      REPORTELISTAEVT('CALLBACK',hObject,eventData,handles,...) calls the local
%      function named CALLBACK in REPORTELISTAEVT.M with the given input arguments.
%
%      REPORTELISTAEVT('Property','Value',...) creates a new REPORTELISTAEVT or raises the
%      existing singleton*.  Starting from the left, property value pairs are
%      applied to the GUI before ReporteListaEvt_OpeningFcn gets called.  An
%      unrecognized property name or invalid value makes property application
%      stop.  All inputs are passed to ReporteListaEvt_OpeningFcn via varargin.
%
%      *See GUI Options on GUIDE's Tools menu.  Choose "GUI allows only one
%      instance to run (singleton)".
%
% See also: GUIDE, GUIDATA, GUIHANDLES

% Edit the above text to modify the response to help ReporteListaEvt

% Last Modified by GUIDE v2.5 20-Oct-2023 17:32:15

% Begin initialization code - DO NOT EDIT
gui_Singleton = 1;
gui_State = struct('gui_Name',       mfilename, ...
                   'gui_Singleton',  gui_Singleton, ...
                   'gui_OpeningFcn', @ReporteListaEvt_OpeningFcn, ...
                   'gui_OutputFcn',  @ReporteListaEvt_OutputFcn, ...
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


% --- Executes just before ReporteListaEvt is made visible.
function ReporteListaEvt_OpeningFcn(hObject, eventdata, handles, varargin)
% This function has no output args, see OutputFcn.
% hObject    handle to figure
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)
% varargin   command line arguments to ReporteListaEvt (see VARARGIN)

% Choose default command line output for ReporteListaEvt
handles.output = hObject;

% Update handles structure
guidata(hObject, handles);

% UIWAIT makes ReporteListaEvt wait for user response (see UIRESUME)
% uiwait(handles.figure1);


% --- Outputs from this function are returned to the command line.
function varargout = ReporteListaEvt_OutputFcn(hObject, eventdata, handles) 
% varargout  cell array for returning output args (see VARARGOUT);
% hObject    handle to figure
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Get default command line output from handles structure
varargout{1} = handles.output;



function arclisevt_Callback(hObject, eventdata, handles)
% hObject    handle to arclisevt (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of arclisevt as text
%        str2double(get(hObject,'String')) returns contents of arclisevt as a double


% --- Executes during object creation, after setting all properties.
function arclisevt_CreateFcn(hObject, eventdata, handles)
% hObject    handle to arclisevt (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end

%ABRIR TXT- SELECCIONAR ARCHIVO CON LISTA DE EVENTOS
function pushbutton4_Callback(hObject, eventdata, handles)
global dirtra path1
persistent lastPath 
%Proceso para grabar última carpeta de trabajo
if isempty(lastPath) 
    lastPath = 0;
end    
if lastPath == 0
  [file1,path1] = uigetfile('*.txt');
else
  [file1,path1] = uigetfile([lastPath '*.txt']);
end
if path1 ~= 0
    lastPath = path1;
end
userpath(lastPath)
%Si eligió el archivo se abrira el proceso o solo saldrá un mensaje
if file1==0 
  set(handles.arclisevt,'string','No selecciono archivo txt');
 else
    diryarclista=[path1,file1];
    set(handles.arclisevt,'string',diryarclista);
    global InformacionSismicaRSAS1
    filename2='Informacion-Sismica-RSA.xlsx';
    %Importar datos de base de datos Archivo EXCEL - ESTACIONES
    [~, ~, InformacionSismicaRSAS1] = xlsread(filename2,'Estaciones-Acelerográficas','A2:O50');
    InformacionSismicaRSAS1(cellfun(@(x) ~isempty(x) && isnumeric(x) && isnan(x),InformacionSismicaRSAS1)) = {""};
    idx = cellfun(@ischar, InformacionSismicaRSAS1);
    InformacionSismicaRSAS1(idx) = cellfun(@(x) string(x), InformacionSismicaRSAS1(idx), 'UniformOutput', false);
    listaestaciones=InformacionSismicaRSAS1(:,2);
   % Clear temporary variables
    clearvars idx;
    set(handles.pmEstacion,'String',listaestaciones);
        
end    


%Boton para INICIAR PROCESOS PARA REPORTE
function IniciarRep_Callback(hObject, eventdata, handles)
global dirtra path1 InformacionSismicaRSAS1
global listaevtpro datrepspec datsisenc
global X Ydef Vdef Ddef f E fr Sadef Tdef
corrfil='';
% Leo opciones activadas.
 valcorrLB=get(handles.checkbox1,'Value');
 valaplfil=get(handles.checkbox2,'Value');
 valincubi=get(handles.checkbox3,'Value');
 if valincubi==1 %Abro archivo de excel con catalogo sísmico y cargo en catalogo"
     nomarcxls='Informacion-Sismica-RSA.xlsx';
     hojacat='Catálogo-de-Eventos-Sísmicos'; %NOTA HAY DOS HOJAS ESTA TIENE SOLO DESDE 2020
     rango='A2:T38912'; %'Editado archivo solo hay desde 1998
     %catalogo=readtable(nomarcxls,'sheet',hoja,'Range',rango,'ReadVariableNames',true);
     % Importo tabla a un cell array
     [~, ~, InformacionSismicaRSA] = xlsread(nomarcxls,hojacat,rango);
     InformacionSismicaRSA(cellfun(@(x) ~isempty(x) && isnumeric(x) && isnan(x),InformacionSismicaRSA)) = {""};
     idx = cellfun(@ischar, InformacionSismicaRSA);
     InformacionSismicaRSA(idx) = cellfun(@(x) string(x), InformacionSismicaRSA(idx), 'UniformOutput', false);
     % Clear temporary variables
     clearvars idx;
     indicecatalogo=double.empty;
     indcatstr=(InformacionSismicaRSA(:,1));
     tamcat=size(indcatstr);
    %for j=1:tamcat
         indicecatalogo=(InformacionSismicaRSA(:,1));
     %end    
 end
 
  %Abro Archivo con el listado de texto
fullfile1=get(handles.arclisevt,'string');
fid=fopen(fullfile1,'r');
ind=1;
while 1
   tline = fgetl(fid);
   if ~ischar(tline), break, end
   listaevt{ind,1}=char(tline);
   ind=ind+1;
end
fclose(fid);
numevt=ind-1;

%Leo toda la información de opciones activadas
codsel1=get(handles.uibgCorLinBas,'selectedObject');
tipocorrLB= get(codsel1,'String');
codsel2=get(handles.uibgTipoFiltro,'selectedObject');
tipdefil= get(codsel2,'String');
codsel3=get(handles.uibgConfFiltro,'selectedObject');
confil= get(codsel3,'String'); %Configuracion de filtro
N=str2num(get(handles.edit2,'string'));
finf=str2num(get(handles.edit3,'string'));
fsup=str2num(get(handles.edit4,'string'));
listaestaciones=get(handles.pmEstacion,'string');
posest=get(handles.pmEstacion,'Value');
nomest=char(listaestaciones(posest));
%leo el orden de los canales seleccionado
lisordencanal=get(handles.ordencanal,'string');
posordencanal=get(handles.ordencanal,'Value');
ordendecanales=char(lisordencanal(posordencanal));
latiest=cell2mat(InformacionSismicaRSAS1(posest,3));
longest=cell2mat(InformacionSismicaRSAS1(posest,4));
asnmest=cell2mat(InformacionSismicaRSAS1(posest,5));
listauniacel=get(handles.pmUnidadAcel,'string');
posuniacel=get(handles.pmUnidadAcel,'Value');
uniacel=char(listauniacel(posuniacel));
porcamort=str2num(get(handles.amortigua,'string'));
mindisepival=str2num(get(handles.mindisepi,'string'));
maxdisepival=str2num(get(handles.maxdisepi,'string'));
minprofval=str2num(get(handles.minprof,'string'));
maxprofval=str2num(get(handles.maxprof,'string'));
minmagnval=str2num(get(handles.minmagn,'string'));
maxmagnval=str2num(get(handles.maxmagn,'string'));
nombrecanal1=get(handles.NomCan1,'string');
nombrecanal2=get(handles.NomCan2,'string');
nombrecanal3=get(handles.NomCan3,'string');
%Guardo Datos para Encabezados de Reportes
datrepspec{1}=nomest;
datrepspec{2}=latiest;
datrepspec{3}=longest;
datrepspec{4}=asnmest;
datrepspec{5}=uniacel;
datrepspec{6}=mindisepival;
datrepspec{7}=maxdisepival;
datrepspec{8}=minprofval;
datrepspec{9}=maxprofval;
datrepspec{10}=minmagnval;
datrepspec{11}=maxmagnval;
datrepspec{21}=nombrecanal1;
datrepspec{22}=nombrecanal2;
datrepspec{23}=nombrecanal3;
%Configuro figuras para graficos...
 axes(handles.Canal1);
 hold on;
 xlabel('Periodo (T) seg.','FontSize',8);
 ylabel('Sa/Sa(0)','FontSize',8);
 title(nombrecanal1);
 set(handles.Canal1,'FontSize',8);
 axes(handles.Canal2);
 hold on;
 xlabel('Periodo (T) seg.','FontSize',8);
 ylabel('Sa/Sa(0)','FontSize',8);
 title(nombrecanal2);
 set(handles.Canal2,'FontSize',8);    
 axes(handles.Canal3);
 hold on;
 xlabel('Periodo (T) seg.','FontSize',8);
 ylabel('Sa/Sa(0)','FontSize',8);
 title(nombrecanal3);
 set(handles.Canal3,'FontSize',8);   
 
%%Bucle principal de procesos
ipro=0;
isp=0;
evtnoe=0;
for ind1=1:numevt
    X=double.empty;
    Ydef=double.empty;
    Vdef=double.empty;
    Ddef=double.empty;
    f=double.empty;
    E=double.empty;
    fr=double.empty;
    Sadef=double.empty;
    Tdef=double.empty;
    textofh=char.empty;
    if isempty(listaevt(ind1,1)), break, end
    nomarcori=char(listaevt(ind1,1));
    %Se lee metadatos del archivo para saber la fecha y hora de creación
    %x = dir(fullfile(path1,nomarcori));
    %textofh=strsplit(x.date," ");
    %Asigno datos de fecha y hora a cada variable
    %fecha=char(textofh(1));
    %hora=char(textofh(2));
    %diaevento=fecha(1:2);
    %mesevento=fecha(end-8:6);
    %anioevento=fecha(end-3:end);
    %horareg=hora(1:2);
    %minureg=hora(4:5);
    %segureg=hora(7:8);
    %switch (mesevento)
    %case 'ene'
    %   mesevento2d='01';
    %case 'feb'
    %   mesevento2d='02';
    %case 'mar'
    %   mesevento2d='03';
    %case 'abr'
    %   mesevento2d='04';
    %case 'may'
    %   mesevento2d='05';
    %case 'jun'
    %   mesevento2d='06';
    %case 'jul'
    %   mesevento2d='07';
    %case 'ago'
    %   mesevento2d='08';
    %case 'sep'
    %   mesevento2d='09';
    %case 'oct'
    %   mesevento2d='10';
    %case 'nov'
    %   mesevento2d='11';
    %case 'dic'
    %   mesevento2d='12';
    %otherwise
    %   disp(['mes mal ingresado', mesevento]) 
    %end
    
    %Se lee datos a partir del nombre del archivo
    anioevento=nomarcori(1:4);
    mesevento2d=nomarcori(5:6);
    diaevento=nomarcori(7:8);
    horareg=nomarcori(9:10);
    minureg=nomarcori(11:12);
    file1=[anioevento mesevento2d diaevento horareg minureg '.EVT'];
    nomfil2=[anioevento '-' mesevento2d diaevento horareg minureg];
    segreg='00';
    fechasis=[anioevento '/' mesevento2d '/' diaevento];
    horasis=[horareg ':' minureg];
    identificaNum=str2num([anioevento mesevento2d diaevento horareg minureg segreg]);
    %Busco si evento está en catalogo para calcular distancias, y filtrar segun
    %magnitud y profundidad
    %Pasos buscar Ubicacion de evento segun fecha en catálogo
    valejemplo=indicecatalogo{1,1};
    if valincubi==1 
        b=1;
        for k = 1 : tamcat
         if isequal(indicecatalogo{k,1},identificaNum);
            ubieveigual(b)=k;
            b=b+1;
         end  
        end
    end    
    if any(b>1)
      latieve= cell2mat(InformacionSismicaRSA(ubieveigual(1),8));%latitud;
      longeve= cell2mat(InformacionSismicaRSA(ubieveigual(1),9));%longitud
      profeve= cell2mat(InformacionSismicaRSA(ubieveigual(1),10));%prof km
      magneve= cell2mat(InformacionSismicaRSA(ubieveigual(1),16));%Magnitud
      unimageve=char(InformacionSismicaRSA{ubieveigual(1),17});%Unidad de Magnitud
      fueneve=char(InformacionSismicaRSA{ubieveigual(1),18});%Fuente de Evento
      ubiceve=char(InformacionSismicaRSA{ubieveigual(1),20});%Ubicación de Evento
      disepi = (((latiest-latieve)*110.60).^2+((longest-longeve)*111.32).^2).^0.5;
      
      if and(and(disepi<maxdisepival,disepi>mindisepival),and(and(profeve<maxprofval,profeve>minprofval),and(magneve>minmagnval,magneve<maxmagnval)))
          ipro=ipro+1;  
          listaevtpro{ipro,1}=char(listaevt(ind1,1));
          listaevtpro{ipro,2}=char(file1);
          listaevtpro{ipro,3}=[anioevento mesevento2d diaevento horareg minureg segreg];
          listaevtpro{ipro,4}=char(fechasis);
          listaevtpro{ipro,5}=char(horasis);
          listaevtpro{ipro,6}= cell2mat(InformacionSismicaRSA(ubieveigual(1),8));%latitud
          listaevtpro{ipro,7}= cell2mat(InformacionSismicaRSA(ubieveigual(1),9));%longitud
          listaevtpro{ipro,8}= cell2mat(InformacionSismicaRSA(ubieveigual(1),10));%prof km
          listaevtpro{ipro,9}= cell2mat(InformacionSismicaRSA(ubieveigual(1),16));%Magnitud
          listaevtpro{ipro,10}=char(InformacionSismicaRSA{ubieveigual(1),17});%Unid.Mag
          %Copio archivo a carpeta de trabajo
          command = ['copy ' path1 nomarcori ' ' dirtra];
          status = system(command);
          if nomarcori~=file1
              %cambio nombre
              command = ['RENAME ' nomarcori ' ' file1];%
              status = system(command);
          end    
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
          nomarchenc= [nomfil '.SHG'];
          %Lectura de datos de acelerógrafos  
          Y1 = load (nomarchC1);
          Y2 = load (nomarchC2);
          Y3 = load (nomarchC3); 
          %Lectura de informacion de encabezado archivo .SHG
          fid=fopen(nomarchenc,'r');
          ind2=1;
          while 1
           tline = fgetl(fid);
           if ~ischar(tline), break, end
           %disp(tline);
           encabezado{ind2}=tline;
           ind2=ind2+1;
          end
          fclose(fid);
          fila2=char(encabezado(2));
          fila3=char(encabezado(3));
          fila4=char(encabezado(4));
          nroserie=fila2(end-4:end)
          cini=strfind(fila3,'ID: ');
          cfin=strfind(fila3,',');
          nomestevt=fila3(cini+4:cfin-1);
          NMS=str2num(fila4(end-3:end));
          %asigno datos iniciales de variables
          NDD = length(Y1);
          inidom = 0;
          findom = NDD/NMS;
          deltat= 1/NMS;
          X= 0:deltat:findom-deltat;
          YG1=double.empty;
          YG2=double.empty;
          YG3=double.empty;
          Yf1=double.empty;
          Yf2=double.empty;
          Yf3=double.empty;
          SismoC1=double.empty;
          SismoC2=double.empty;
          SismoC3=double.empty;
          SismoC1(:,1)=X; %Tiempo canal uno
          SismoC1(:,2)=Y1; %Aceleración canal uno
          SismoC2(:,1)=X; %Tiempo canal dos
          SismoC2(:,2)=Y2; %Aceleración canal dos
          SismoC3(:,1)=X; %Tiempo canal tres
          SismoC3(:,2)=Y3; %Aceleración canal tres
          corrfil="";   
          if valcorrLB==1
              switch tipocorrLB
                case 'Constante'
                   [YcLB,VcLB,DcLB]= corregirlineabasecons(SismoC1);
                   YG1=YcLB(:,2)';
                   [YcLB,VcLB,DcLB]= corregirlineabasecons(SismoC2);
                   YG2=YcLB(:,2)';
                   [YcLB,VcLB,DcLB]= corregirlineabasecons(SismoC3);
                   YG2=YcLB(:,2)';
                   corrfil='Corrección de Linea Base por const.';
               case 'General'
                   [T,YcLB,VcLB,DcLB] = Correccion(SismoC1);
                   YG1=YcLB';
                   [T,YcLB,VcLB,DcLB] = Correccion(SismoC2);
                   YG2=YcLB';
                   [T,YcLB,VcLB,DcLB] = Correccion(SismoC3);
                   YG3=YcLB';
                   corrfil='Corrección para señal sísmica';
              end
          else
              YG1=Y1;
              YG2=Y2;
              YG3=Y3;
              corrfil='Sin corregir Linea Base';
          end
          SismoC1(:,2)=YG1'; %Asigno aceleración corregida o no.
          SismoC2(:,2)=YG2'
          SismoC3(:,2)=YG3'
          if valaplfil==1
              switch tipdefil
               case 'Butterworth'
                   [t,Yfil,Vfil,Dfil ]=FiltroButterworth(SismoC1,N,finf,fsup,confil);
                   Yf1 = Yfil';
                   [t,Yfil,Vfil,Dfil ]=FiltroButterworth(SismoC2,N,finf,fsup,confil);
                   Yf2 = Yfil';
                   [t,Yfil,Vfil,Dfil ]=FiltroButterworth(SismoC3,N,finf,fsup,confil);
                   Yf3 = Yfil';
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
          if isempty(Yf1)
              Ydef1=YG1;
              Ydef2=YG2;
              Ydef3=YG3;
          else
              Ydef1=Yf1;
              Ydef2=Yf2;
              Ydef3=Yf3;
          end
          SismoC1(:,2)=Ydef1; %Asigno aceleración corregida o no.
          SismoC2(:,2)=Ydef2;
          SismoC3(:,2)=Ydef3;
          %calculo Velocidad y desplazamiento
          TV1=IntegralNumerica(SismoC1); %Velocidad canal 1
          TD1=IntegralNumerica(TV1); %Desplazamiento canal 1
          Vdef1=TV1(:,2)';
          Ddef1=TD1(:,2)';
          
          TV2=IntegralNumerica(SismoC2); %Velocidad canal 2
          TD2=IntegralNumerica(TV2); %Desplazamiento canal 2
          Vdef2=TV2(:,2)';
          Ddef2=TD2(:,2)';
          
          TV3=IntegralNumerica(SismoC3); %Velocidad canal 2
          TD3=IntegralNumerica(TV3); %Desplazamiento canal 2
          Vdef3=TV3(:,2)';
          Ddef3=TD3(:,2)';
          
          acelmax1= max(max(Ydef1),abs(min(Ydef1)));
          acelmax2= max(max(Ydef2),abs(min(Ydef2)));
          acelmax3= max(max(Ydef3),abs(min(Ydef3)));
        %PROCESO PARA GENERAR ESPECTROS...
          % Variables que requiero:     (uniacel,X,Y)
          %global Tdef Sadef fr f E
          %Ye = Ydef1;
          % Sismo(:,1)=X; %Tiempo
          % Sismo(:,2)=Ye; %Aceleración
          dt=X(2)-X(1);
          Tmin=0.05;
          Tmax=3;
          damp=5;
          damp=str2num(get(handles.amortigua,'string'));
          damp=damp/100;
          %CANAL1
          [Tc1,Spac1,Spvc1,Sdc1,Sac1,Svc1]=response_spectra(Ydef1,dt,damp,Tmin,Tmax);
          [Tc2,Spac2,Spvc2,Sdc2,Sac2,Svc2]=response_spectra(Ydef2,dt,damp,Tmin,Tmax);
          [Tc3,Spac3,Spvc3,Sdc3,Sac3,Svc3]=response_spectra(Ydef3,dt,damp,Tmin,Tmax);
          ze=length(Tc1);
          % SE ADICIONA ACEL. MAX PARA T=0;
          Samaxc1=max(max(Ydef1),abs(min(Ydef1)));
          Samaxc2=max(max(Ydef2),abs(min(Ydef2)));
          Samaxc3=max(max(Ydef3),abs(min(Ydef3)));
          SadefC1(1)=Samaxc1;
          SadefC2(1)=Samaxc2;
          SadefC3(1)=Samaxc3;
          Tdef(1)=0;
          fr(1)=3333;
          for ind=2:ze+1
            SadefC1(ind)=Spac1(ind-1);
            SadefC2(ind)=Spac2(ind-1);
            SadefC3(ind)=Spac3(ind-1);
            Tdef(ind)=T(ind-1);
            fr(ind)=1/T(ind-1);
          end
          fr=fr';
          SadefC1=SadefC1';
          SadefC2=SadefC2';
          SadefC3=SadefC3';
          Tdef=Tdef';
          %TERMINA PROCESO GENERAR ESPECTROS
          acelmax1str=sprintf('%7.3f',acelmax1);
          acelmax2str=sprintf('%7.3f',acelmax2);
          acelmax3str=sprintf('%7.3f',acelmax3);
%Asigno valores a gravar
          listaevtpro{ipro,11}=char(acelmax1str);
          listaevtpro{ipro,12}=char(acelmax2str);
          listaevtpro{ipro,13}=char(acelmax3str);     
          %Bucle para guardar espectros Normalizados
          tamespec=length(SadefC1);
          for i=1:tamespec
              indvC1=i+13;
              indvC2=i+13+61;
              indvC3=i+13+61+61;
              listaevtpro{ipro,indvC1}=SadefC1(i)/acelmax1;
              listaevtpro{ipro,indvC2}=SadefC2(i)/acelmax2;
              listaevtpro{ipro,indvC3}=SadefC3(i)/acelmax3;
          end
          %Subo Espectro a graficas
          axes(handles.Canal1);
          plot(Tdef,SadefC1/acelmax1);
          axes(handles.Canal2);
          plot(Tdef,SadefC2/acelmax2);
          axes(handles.Canal3);
          plot(Tdef,SadefC3/acelmax3);
          %Envio a imprimir y generar archivos de texto
          datsisenc{1,1}= num2str(identificaNum);
          datsisenc{1,2}=anioevento;
          datsisenc{1,3}=mesevento2d;
          datsisenc{1,4}=diaevento;
          datsisenc{1,5}=horareg;
          datsisenc{1,6}=minureg;
          datsisenc{1,7}=segreg;
          datsisenc{1,8}=num2str(latieve);%latitud evento
          datsisenc{1,9}=num2str(longeve);%longitud evento
          datsisenc{1,10}=num2str(profeve);%prof km evento
          datsisenc{1,11}=num2str(magneve);%Magnitud evento
          datsisenc{1,12}=unimageve;%Unidad de Magnitud
          datsisenc{1,13}=fueneve;%Fuente de Ubicación
          datsisenc{1,14}=ubiceve;%Ubicación de evento
          datsisenc{1,15}=nomest;%Nombre de Estación
           latiestpr=sprintf('%.4f',latiest);
           longestpr=sprintf('%.4f',longest);
           asnmestpr=sprintf('%.0f',asnmest);
          datsisenc{1,16}=latiestpr;%Latitud de Estación
          datsisenc{1,17}=longestpr;%Longitud de Estación
          datsisenc{1,18}=asnmestpr;%Altura sobre el Nivel del mar de Estación
          datsisenc{1,19}=[path1 file1]; %Ubicación y nombre de archivo procesado          
          datsisenc{1,20}=num2str(1);%Primera linea de archivo a leer
          datsisenc{1,21}=num2str(NDD);%Última línea de archivo a leer
          datsisenc{1,22}=num2str(NMS); %Nro de Muestras por segundo
          datsisenc{1,23}=uniacel; %Unidad en que está la aceleración
          datsisenc{1,24}=num2str(1);%Factor a escalar el acelerograma
          datsisenc{1,25}=nroserie;%Número de serie del equipo
          datsisenc{1,26}=ordendecanales(1:4); %eje canal 1
          datsisenc{1,27}=ordendecanales(6:9); %eje canal 2
          datsisenc{1,28}=ordendecanales(11:14);%eje canal 3
          datsisenc{1,29}=porcamort%amortiguamiento
          datsisenc{1,30}=corrfil;%Filtroa Aplicados
          datsisenc{1,31}='1';%Bandera de impresión PDF
          datsisenc{1,32}=nomest;%ID de la Estación
          %Guardo los datos de las señales y espectros
          Ydef=double.empty;
          Vdef=double.empty;
          Ddef=double.empty;
          %X=X; se mantiene el eje de ordenadas
          Ydef=Ydef1; %aceleraciones canal 1
          Vdef=Vdef1; %velocidad canal 1
          Ddef=Ddef1; %Desplazamiento canal 1
          [f,E] = EspFourier(SismoC1);
          Sadef=SadefC1;
          ReporteAcel;
          
          datsisenc{1,26}=ordendecanales(6:9); %eje canal 1
          Ydef=Ydef2; %aceleraciones canal 2
          Vdef=Vdef2; %velocidad canal 2
          Ddef=Ddef2; %Desplazamiento canal 2
          [f,E] = EspFourier(SismoC2);
          Sadef=SadefC2;
          ReporteAcel;
          
          datsisenc{1,26}=ordendecanales(11:14);%eje canal 3
          Ydef=Ydef3; %aceleraciones canal 3
          Vdef=Vdef3; %velocidad canal 3
          Ddef=Ddef3; %Desplazamiento canal 3
          [f,E] = EspFourier(SismoC3);
          Sadef=SadefC3;
          ReporteAcel;
          %Se pone el orden de canal como es
          datsisenc{1,26}=ordendecanales(1:4); %eje canal 1
          datsisenc{1,27}=ordendecanales(5:9); %eje canal 2
          datsisenc{1,28}=ordendecanales(11:14);%eje canal 3
         
          %Envio a guardar archivos creados en carpeta
          command = ['MKDIR ' path1 nomfil];
          status = system(command);
          command = ['MOVE ' dirtra '\' nomfil '.* ' path1 nomfil ];
          status = system(command);
          command = ['MOVE ' path1 nomfil2 '*.* ' path1 nomfil ];
          status = system(command);
          %Elimino archivos
          %command = ['DEL ' nomfil '.1g1'];
          %status = system(command);
          %command = ['DEL ' nomfil '.2g2'];
          %status = system(command);
          %command = ['DEL ' nomfil '.3g3'];
          %status = system(command);
          %command = ['DEL ' nomfil '.SHG'];
          %status = system(command);
      else
          isp=isp+1;
          listaevtsp{isp}=char(listaevt(ind1,1));
      end
    else
        evtnoe=evtnoe+1;
        listaevtnoe{evtnoe}=char(listaevt(ind1,1));
    end    
end
datrepspec{12}=corrfil;
datrepspec{13}=numevt;
datrepspec{14}=ipro;
datrepspec{15}='Sin asignar';
datrepspec{16}='Sin asignar';
datrepspec{17}='Sin asignar';
datrepspec{18}='Sin asignar';
datrepspec{19}=1;
datrepspec{20}=1;
% PROCESO PARA CALCULAR ENVOLVENTE, MEDIA Y DESVIACIÓN ESTANDAR
for i=1:ipro
    for j=1:61
        indC1=j+13;
        indC2=j+74;
        indC3=j+135;
        SaNC1(j)=cell2mat(listaevtpro(i,indC1));
        SaNC2(j)=cell2mat(listaevtpro(i,indC2));
        SaNC3(j)=cell2mat(listaevtpro(i,indC3));
        matespecC1(i,j)=cell2mat(listaevtpro(i,indC1));
        matespecC2(i,j)=cell2mat(listaevtpro(i,indC2));
        matespecC3(i,j)=cell2mat(listaevtpro(i,indC3));
    end
end
%Calculo envolvente, media y desviacion estandar, pongo en tablas, preparo
%para graficas
EnvC1=max(matespecC1);
EnvC2=max(matespecC2);
EnvC3=max(matespecC3);
PromC1=mean(matespecC1);
PromC2=mean(matespecC2);
PromC3=mean(matespecC3);
desestC1=std(matespecC1);
desestC2=std(matespecC2);
desestC3=std(matespecC3);
pmasdC1=PromC1+desestC1;
pmasdC2=PromC2+desestC2;
pmasdC3=PromC3+desestC3;
%ADICIONO A LAS GRAFICAS ENVOLVENTE Y MEDIA+DESVIACIÓN ESTANDAR
axes(handles.Canal1);
pec1=plot(Tdef,EnvC1);
pec1.LineWidth=2;
pc1=plot(Tdef,pmasdC1);
pc1.LineWidth=2;

axes(handles.Canal2);
pec2=plot(Tdef,EnvC2);
pec2.LineWidth=2;
pc2=plot(Tdef,pmasdC2);
pc2.LineWidth=2;
   
axes(handles.Canal3);
pec3=plot(Tdef,EnvC3);
pec3.LineWidth=2;
pc3=plot(Tdef,pmasdC3);
pc3.LineWidth=2;
%GUARDO EN ULTIMAS FILAS ENVOLVENTE Y MEDIA+DESVIACIÓN ESTANDAR
for j=1:61
        indC1=j+13;
        indC2=j+74;
        indC3=j+135;
        listaevtpro{ipro+1,indC1}=EnvC1(j);
        listaevtpro{ipro+1,indC2}=EnvC2(j);
        listaevtpro{ipro+1,indC3}=EnvC3(j);
        listaevtpro{ipro+2,indC1}=pmasdC1(j);
        listaevtpro{ipro+2,indC2}=pmasdC2(j);
        listaevtpro{ipro+2,indC3}=pmasdC3(j);
end

resumen1= ['Eventos procesados:  ' num2str(ipro)];
resumen2= ['Eventos no ubicados: ' num2str(evtnoe)];
resumen3= ['Eventos no cumplen:  ' num2str(isp)];
resumen4= ['Total Eventos:       ' num2str(numevt)];
msgbox(['Operación Terminada ' resumen1 ' ' resumen2 ' ' resumen3 ' ' resumen4],'RESUMEN');
set(handles.envolvente,'Enable','on');
set(handles.mediaydes,'Enable','on');
set(handles.pushbutton6,'Enable','on');
set(handles.GenerarPDF,'Enable','on');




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
valincubi=get(handles.checkbox3,'Value');
if valincubi==1
    set(handles.mindisepi,'Enable','on')
    set(handles.maxdisepi,'Enable','on')
    set(handles.minprof,'Enable','on')
    set(handles.maxprof,'Enable','on')
    set(handles.minmagn,'Enable','on')
    set(handles.maxmagn,'Enable','on')
else
    set(handles.mindisepi,'Enable','off')
    set(handles.maxdisepi,'Enable','off')
    set(handles.minprof,'Enable','off')
    set(handles.maxprof,'Enable','off')
    set(handles.minmagn,'Enable','off')
    set(handles.maxmagn,'Enable','off')
end
    
    
% Hint: get(hObject,'Value') returns toggle state of checkbox3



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





% CANCELAR O SALIR DE PROCESO
function pbCancelar_Callback(hObject, eventdata, handles)
global rutas
path(rutas)
close (gcbf);


% --- Executes on selection change in pmUnidadAcel.
function pmUnidadAcel_Callback(hObject, eventdata, handles)
% hObject    handle to pmUnidadAcel (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: contents = cellstr(get(hObject,'String')) returns pmUnidadAcel contents as cell array
%        contents{get(hObject,'Value')} returns selected item from pmUnidadAcel


% --- Executes during object creation, after setting all properties.
function pmUnidadAcel_CreateFcn(hObject, eventdata, handles)
% hObject    handle to pmUnidadAcel (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: popupmenu controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function amortigua_Callback(hObject, eventdata, handles)
% hObject    handle to amortigua (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of amortigua as text
%        str2double(get(hObject,'String')) returns contents of amortigua as a double


% --- Executes during object creation, after setting all properties.
function amortigua_CreateFcn(hObject, eventdata, handles)
% hObject    handle to amortigua (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end


% Lista de estaciones debe elegir una para activar el boton iniciar
function pmEstacion_Callback(hObject, eventdata, handles)
global InformacionSismicaRSAS1
set(handles.IniciarRep,'enable','on');
posest=get(handles.pmEstacion,'Value');
can1=char(InformacionSismicaRSAS1{posest,13});
can2=char(InformacionSismicaRSAS1{posest,14});
can3=char(InformacionSismicaRSAS1{posest,15});
%Asigno orden a las etiquetas del fig
set(handles.NomCan1,'string',can1);
set(handles.NomCan2,'string',can2);
set(handles.NomCan3,'string',can3);
ordendecanalesacel=[can1 ' ' can2 ' ' can3]; %Oren de canales segun tabla de estaciones
lisordencanal=get(handles.ordencanal,'string');
posordencanal=get(handles.ordencanal,'Value');
ordendecanales=char(lisordencanal(posordencanal));
poscorr=0;
if not(strcmp(ordendecanales, ordendecanalesacel))
    tamlistaorden=length(lisordencanal);
    for i = 1:tamlistaorden
        valacom = char(lisordencanal{i}),
        if strcmp(valacom, ordendecanalesacel)
          poscorr=i;
        end
    end
    if poscorr==0
        msgbox(['Seccionar el orden de los canales adecuadamente','ORDEN DE CANALES']);
    end 
    set(handles.ordencanal,'value',poscorr);
end


% --- Executes during object creation, after setting all properties.
function pmEstacion_CreateFcn(hObject, eventdata, handles)
% hObject    handle to pmEstacion (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: popupmenu controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function pushbutton6_Callback(hObject, eventdata, handles)
%Función Guardar en Archivo .XLSX
global listaevtpro datrepspec
nombrecanal1=get(handles.NomCan1,'string');
nombrecanal2=get(handles.NomCan2,'string');
nombrecanal3=get(handles.NomCan3,'string');
listaestacion=get(handles.pmEstacion,'string');
vallistaest=get(handles.pmEstacion,'value');
nomest=listaestacion(vallistaest);
nomarchivoxlsrep=['Reporte-' nomest '.xlsx']; 
[nomarchivoxlsrep,dirarcxlsx]=uiputfile({'*.xlsx', 'Archivo XLSX'}, 'Guardar Como');
filename=nomarchivoxlsrep;
datrepspec{15}=nomarchivoxlsrep;
datrepspec{16}=dirarcxlsx;
datrepspec{21}=nombrecanal1;
datrepspec{22}=nombrecanal2;
datrepspec{23}=nombrecanal3;
A=listaevtpro;
%Preparo datos para guardar.
latiest=cell2mat(datrepspec(2));
longest=cell2mat(datrepspec(3));
asnmest=cell2mat(datrepspec(4));
diepmin=cell2mat(datrepspec(6));
diepmax=cell2mat(datrepspec(7));
profmin=cell2mat(datrepspec(8));
profmax=cell2mat(datrepspec(9));
magnmin=cell2mat(datrepspec(10));
magnmax=cell2mat(datrepspec(11));
totreg=cell2mat(datrepspec(13));
numevepro=cell2mat(datrepspec(14));
valenv=cell2mat(datrepspec(19));
valmmd=cell2mat(datrepspec(20));
latiestpr=sprintf('%.4f',latiest);
longestpr=sprintf('%.4f',longest);
asnmestpr=sprintf('%.0f',asnmest);
diepminpr=sprintf('%.0f',diepmin);
diepmaxpr=sprintf('%.0f',diepmax);
profminpr=sprintf('%.0f',profmin);
profmaxpr=sprintf('%.0f',profmax);
magnminpr=sprintf('%.1f',magnmin);
magnmaxpr=sprintf('%.1f',magnmax);
totregpr=sprintf('%.0f',totreg);
numevepropr=sprintf('%.0f',numevepro);
valenvpr=sprintf('%.0f',valenv);
valmmdpr=sprintf('%.0f',valmmd);
%Guardo datos en una MATRIZ
B{1,1}='Estación: ';
B{1,2}=char(datrepspec(1));%Nombre de estacion
B{2,1}='Latitud: ';
B{2,2}=latiestpr; %Latitud
B{3,1}='Longitud: ';
B{3,2}=longestpr; %Longitud
B{4,1}='Alt.(msnm): ';
B{4,2}=asnmestpr; %altura sobre el nivel del mar
B{5,1}='Unidad Acel.: ';
B{5,2}=char(datrepspec(5)); %Unidad Acel.
B{6,1}='Dist. Epic. Min (km): ';
B{6,2}=diepminpr; %Distancia Epicentral Min
B{7,1}='Dist. Epic. Max (km): ';
B{7,2}=diepmaxpr; %Distancia Epicentral Max
B{8,1}='Prof. Min (km): ';
B{8,2}=profminpr; %Profundidad Mínima
B{9,1}='Prof. Max (km): ';
B{9,2}=profmaxpr; %Profundidad Máxima
B{10,1}='Magn. Min (Md): ';
B{10,2}=magnminpr; %Magnitud Mínima
B{11,1}='Magn. Max (Md): ';
B{11,2}=magnmaxpr; %Magnitud Máxima
B{12,1}='Corección y Filtro: ';
B{12,2}=char(datrepspec(12));
B{13,1}='Núm. de Event. Procesados: ';
B{13,2}=numevepropr;
B{14,1}='Total Registros Existentes: ';
B{14,2}=totregpr;
B{15,1}='Nombre Archivo XLS: ';
B{15,2}=char(datrepspec(15));
B{16,1}='Directorio Archivo XLS: ';
B{16,2}=char(datrepspec(16));
B{17,1}='Nombre Archivo PDF: ';
B{17,2}=char(datrepspec(17));
B{18,1}='Directorio Archivo PDF: ';
B{18,2}=char(datrepspec(18));
B{19,1}='Incluye Envolvente: ';
B{19,2}=valenvpr;
B{20,1}='Incluye Media mas desviación Estandar: ';
B{20,2}=valmmdpr;
B{21,1}='Canal 1: ';
B{21,2}=nombrecanal1;
B{22,1}='Canal 2: ';
B{22,2}=nombrecanal2;
B{23,1}='Canal 3: ';
B{23,2}=nombrecanal3;
%Mando a guardar en archivo de excel tipo XLS
sheet1 = 'Reporte' ;
sheet2 = 'Estacion' ;
warning( 'off', 'MATLAB:xlswrite:AddSheet' ) ;
xlswrite(filename,A,sheet1);
xlswrite(filename,B,sheet2);


function GenerarPDF_Callback(hObject, eventdata, handles)
%Funcion para crear Hoja de reporte y guardar en formato PDF
global listaevtpro datrepspec
[nomarcpdf,dirarcpdf]=uiputfile({'*.pdf', 'Archivo PDF'}, 'Guardar Como');
datrepspec{17}=nomarcpdf;
datrepspec{18}=dirarcpdf;
nombrecanal1=get(handles.NomCan1,'string');
nombrecanal2=get(handles.NomCan2,'string');
nombrecanal3=get(handles.NomCan3,'string');
datrepspec{21}=nombrecanal1;
datrepspec{22}=nombrecanal2;
datrepspec{23}=nombrecanal3;
RepSpecAcel;


function maxdisepi_Callback(hObject, eventdata, handles)
% hObject    handle to maxdisepi (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of maxdisepi as text
%        str2double(get(hObject,'String')) returns contents of maxdisepi as a double


% --- Executes during object creation, after setting all properties.
function maxdisepi_CreateFcn(hObject, eventdata, handles)
% hObject    handle to maxdisepi (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function maxprof_Callback(hObject, eventdata, handles)
% hObject    handle to maxprof (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of maxprof as text
%        str2double(get(hObject,'String')) returns contents of maxprof as a double


% --- Executes during object creation, after setting all properties.
function maxprof_CreateFcn(hObject, eventdata, handles)
% hObject    handle to maxprof (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function minmagn_Callback(hObject, eventdata, handles)
% hObject    handle to minmagn (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of minmagn as text
%        str2double(get(hObject,'String')) returns contents of minmagn as a double


% --- Executes during object creation, after setting all properties.
function minmagn_CreateFcn(hObject, eventdata, handles)
% hObject    handle to minmagn (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function mindisepi_Callback(hObject, eventdata, handles)
% hObject    handle to mindisepi (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of mindisepi as text
%        str2double(get(hObject,'String')) returns contents of mindisepi as a double


% --- Executes during object creation, after setting all properties.
function mindisepi_CreateFcn(hObject, eventdata, handles)
% hObject    handle to mindisepi (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function minprof_Callback(hObject, eventdata, handles)
% hObject    handle to minprof (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of minprof as text
%        str2double(get(hObject,'String')) returns contents of minprof as a double


% --- Executes during object creation, after setting all properties.
function minprof_CreateFcn(hObject, eventdata, handles)
% hObject    handle to minprof (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function maxmagn_Callback(hObject, eventdata, handles)
% hObject    handle to maxmagn (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of maxmagn as text
%        str2double(get(hObject,'String')) returns contents of maxmagn as a double


% --- Executes during object creation, after setting all properties.
function maxmagn_CreateFcn(hObject, eventdata, handles)
% hObject    handle to maxmagn (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end


% --- Executes on button press in envolvente.
function envolvente_Callback(hObject, eventdata, handles)
global listaevtpro datrepspec
%Eliminación de todas las graficas
axes(handles.Canal1);
cla;
axes(handles.Canal2);
cla;
axes(handles.Canal3);
cla;
valenv=get(handles.envolvente,'Value');
valmmd=get(handles.mediaydes,'Value');
datrepspec{19}=valenv;
datrepspec{20}=valmmd;
numeventos=cell2mat(datrepspec(14));
%Generación de tablas de graficas
Tdef=0:0.05:3;
for i=1:numeventos
    for j=1:61
        indC1=j+13;
        indC2=j+74;
        indC3=j+135;
        SaNC1(j)=cell2mat(listaevtpro(i,indC1));
        SaNC2(j)=cell2mat(listaevtpro(i,indC2));
        SaNC3(j)=cell2mat(listaevtpro(i,indC3));
        matespecC1(i,j)=cell2mat(listaevtpro(i,indC1));
        matespecC2(i,j)=cell2mat(listaevtpro(i,indC2));
        matespecC3(i,j)=cell2mat(listaevtpro(i,indC3));
    end
  %subo graficas de espectros de nuevo  
  axes(handles.Canal1);
  plot(Tdef,SaNC1);
  axes(handles.Canal2);
  plot(Tdef,SaNC2);
  axes(handles.Canal3);
  plot(Tdef,SaNC3);
end
%Calculo envolvente, media y desviacion estandar, pongo en tablas, preparo
%para graficas
EnvC1=max(matespecC1);
EnvC2=max(matespecC2);
EnvC3=max(matespecC3);
PromC1=mean(matespecC1);
PromC2=mean(matespecC2);
PromC3=mean(matespecC3);
desestC1=std(matespecC1);
desestC2=std(matespecC2);
desestC3=std(matespecC3);
pmasdC1=PromC1+desestC1;
pmasdC2=PromC2+desestC2;
pmasdC3=PromC3+desestC3;
%segun seleccion presento graficas
if and(valenv==1,valmmd==1)
   %se adiciona envolvente y media + desviación estandar
   axes(handles.Canal1);
   pec1=plot(Tdef,EnvC1);
   pec1.LineWidth=2;
   pc1=plot(Tdef,pmasdC1);
   pc1.LineWidth=2;
 
   axes(handles.Canal2);
   pec2=plot(Tdef,EnvC2);
   pec2.LineWidth=2;
   pc2=plot(Tdef,pmasdC2);
   pc2.LineWidth=2;
   
   axes(handles.Canal3);
   pec3=plot(Tdef,EnvC3);
   pec3.LineWidth=2;
   pc3=plot(Tdef,pmasdC3);
   pc3.LineWidth=2;
else
   if and(valenv==1,valmmd==0)
      %se adiciona solo envolvente
     axes(handles.Canal1);
     pec1=plot(Tdef,EnvC1);
     pec1.LineWidth=2;

     axes(handles.Canal2);
     pec2=plot(Tdef,EnvC2);
     pec2.LineWidth=2;
     
     axes(handles.Canal3);
     pec3=plot(Tdef,EnvC3);
     pec3.LineWidth=2;
   else
       if and(valenv==0,valmmd==1)
          % se adiciona solo media mas desviacion estandar
         axes(handles.Canal1);
         pc1=plot(Tdef,pmasdC1);
         pc1.LineWidth=2;
         
         axes(handles.Canal2);
         pc2=plot(Tdef,pmasdC2);
         pc2.LineWidth=2;

         axes(handles.Canal3);
         pc3=plot(Tdef,pmasdC3);
         pc3.LineWidth=2;
       end
   end
end     


% --- Executes on button press in mediaydes.
function mediaydes_Callback(hObject, eventdata, handles)
global listaevtpro datrepspec
%Eliminación de todas las graficas
axes(handles.Canal1);
cla;
axes(handles.Canal2);
cla;
axes(handles.Canal3);
cla;
valenv=get(handles.envolvente,'Value');
valmmd=get(handles.mediaydes,'Value');
datrepspec{19}=valenv;
datrepspec{20}=valmmd;
numeventos=cell2mat(datrepspec(14));
%Generación de tablas de graficas y guardo en Matriz
Tdef=0:0.05:3;
for i=1:numeventos
    for j=1:61
        indC1=j+13;
        indC2=j+74;
        indC3=j+135;
        SaNC1(j)=cell2mat(listaevtpro(i,indC1));
        SaNC2(j)=cell2mat(listaevtpro(i,indC2));
        SaNC3(j)=cell2mat(listaevtpro(i,indC3));
        matespecC1(i,j)=cell2mat(listaevtpro(i,indC1));
        matespecC2(i,j)=cell2mat(listaevtpro(i,indC2));
        matespecC3(i,j)=cell2mat(listaevtpro(i,indC3));
    end
  %subo graficas de espectros de nuevo
  axes(handles.Canal1);
  plot(Tdef,SaNC1);
  axes(handles.Canal2);
  plot(Tdef,SaNC2);
  axes(handles.Canal3);
  plot(Tdef,SaNC3);
end
%Calculo envolvente, media y desviacion estandar, pongo en tablas, preparo
%para graficas
EnvC1=max(matespecC1);
EnvC2=max(matespecC2);
EnvC3=max(matespecC3);
PromC1=mean(matespecC1);
PromC2=mean(matespecC2);
PromC3=mean(matespecC3);
desestC1=std(matespecC1);
desestC2=std(matespecC2);
desestC3=std(matespecC3);
pmasdC1=PromC1+desestC1;
pmasdC2=PromC2+desestC2;
pmasdC3=PromC3+desestC3;
%segun seleccion presento graficas
if and(valenv==1,valmmd==1)
   %se adiciona envolvente y media + desviación estandar
   axes(handles.Canal1);
   pec1=plot(Tdef,EnvC1);
   pec1.LineWidth=2;
   pc1=plot(Tdef,pmasdC1);
   pc1.LineWidth=2;
 
   axes(handles.Canal2);
   pec2=plot(Tdef,EnvC2);
   pec2.LineWidth=2;
   pc2=plot(Tdef,pmasdC2);
   pc2.LineWidth=2;
   
   axes(handles.Canal3);
   pec3=plot(Tdef,EnvC3);
   pec3.LineWidth=2;
   pc3=plot(Tdef,pmasdC3);
   pc3.LineWidth=2;
else
   if and(valenv==1,valmmd==0)
      %se adiciona solo envolvente
     axes(handles.Canal1);
     pec1=plot(Tdef,EnvC1);
     pec1.LineWidth=2;

     axes(handles.Canal2);
     pec2=plot(Tdef,EnvC2);
     pec2.LineWidth=2;
     
     axes(handles.Canal3);
     pec3=plot(Tdef,EnvC3);
     pec3.LineWidth=2;
   else
       if and(valenv==0,valmmd==1)
          % se adiciona solo media mas desviacion estandar
         axes(handles.Canal1);
         pc1=plot(Tdef,pmasdC1);
         pc1.LineWidth=2;
         
         axes(handles.Canal2);
         pc2=plot(Tdef,pmasdC2);
         pc2.LineWidth=2;

         axes(handles.Canal3);
         pc3=plot(Tdef,pmasdC3);
         pc3.LineWidth=2;
       end
   end
end      



function NomCan1_Callback(hObject, eventdata, handles)
% hObject    handle to NomCan1 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of NomCan1 as text
%        str2double(get(hObject,'String')) returns contents of NomCan1 as a double


% --- Executes during object creation, after setting all properties.
function NomCan1_CreateFcn(hObject, eventdata, handles)
% hObject    handle to NomCan1 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function NomCan2_Callback(hObject, eventdata, handles)
% hObject    handle to NomCan2 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of NomCan2 as text
%        str2double(get(hObject,'String')) returns contents of NomCan2 as a double


% --- Executes during object creation, after setting all properties.
function NomCan2_CreateFcn(hObject, eventdata, handles)
% hObject    handle to NomCan2 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end



function NomCan3_Callback(hObject, eventdata, handles)
% hObject    handle to NomCan3 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Hints: get(hObject,'String') returns contents of NomCan3 as text
%        str2double(get(hObject,'String')) returns contents of NomCan3 as a double


% --- Executes during object creation, after setting all properties.
function NomCan3_CreateFcn(hObject, eventdata, handles)
% hObject    handle to NomCan3 (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: edit controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end


% --- Executes on selection change in ordencanal.
function ordencanal_Callback(hObject, eventdata, handles)
lisordencanal=get(handles.ordencanal,'string');
posordencanal=get(handles.ordencanal,'Value');
ordendecanales=char(lisordencanal(posordencanal));
can1=ordendecanales(1:4);
can2=ordendecanales(6:9);
can3=ordendecanales(11:14);
%Asigno orden a las etiquetas del fig
set(handles.NomCan1,'string',can1);
set(handles.NomCan2,'string',can2);
set(handles.NomCan3,'string',can3);




% --- Executes during object creation, after setting all properties.
function ordencanal_CreateFcn(hObject, eventdata, handles)
% hObject    handle to ordencanal (see GCBO)
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    empty - handles not created until after all CreateFcns called

% Hint: popupmenu controls usually have a white background on Windows.
%       See ISPC and COMPUTER.
if ispc && isequal(get(hObject,'BackgroundColor'), get(0,'defaultUicontrolBackgroundColor'))
    set(hObject,'BackgroundColor','white');
end
