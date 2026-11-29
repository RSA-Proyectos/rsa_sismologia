function varargout = RepSpecAcel(varargin)
% REPSPECACEL MATLAB code for RepSpecAcel.fig
%      REPSPECACEL, by itself, creates a new REPSPECACEL or raises the existing
%      singleton*.
%
%      H = REPSPECACEL returns the handle to a new REPSPECACEL or the handle to
%      the existing singleton*.
%
%      REPSPECACEL('CALLBACK',hObject,eventData,handles,...) calls the local
%      function named CALLBACK in REPSPECACEL.M with the given input arguments.
%
%      REPSPECACEL('Property','Value',...) creates a new REPSPECACEL or raises the
%      existing singleton*.  Starting from the left, property value pairs are
%      applied to the GUI before RepSpecAcel_OpeningFcn gets called.  An
%      unrecognized property name or invalid value makes property application
%      stop.  All inputs are passed to RepSpecAcel_OpeningFcn via varargin.
%
%      *See GUI Options on GUIDE's Tools menu.  Choose "GUI allows only one
%      instance to run (singleton)".
%
% See also: GUIDE, GUIDATA, GUIHANDLES

% Edit the above text to modify the response to help RepSpecAcel

% Last Modified by GUIDE v2.5 06-Oct-2021 12:03:06

% Begin initialization code - DO NOT EDIT
gui_Singleton = 1;
gui_State = struct('gui_Name',       mfilename, ...
                   'gui_Singleton',  gui_Singleton, ...
                   'gui_OpeningFcn', @RepSpecAcel_OpeningFcn, ...
                   'gui_OutputFcn',  @RepSpecAcel_OutputFcn, ...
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


% --- Executes just before RepSpecAcel is made visible.
function RepSpecAcel_OpeningFcn(hObject, eventdata, handles, varargin)
global listaevtpro datrepspec
handles.output = hObject;
guidata(hObject, handles);
imlogoudc=imread('LogoUdeC-H.jpg');
axes(handles.LogoUdeC);
imshow(imlogoudc);
imlogorsa=imread('LogoRSA.jpg');
axes(handles.LogoRSA);
imshow(imlogorsa);
%Lleno datos de encabezado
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
nombrecanal1=char(datrepspec(21));
nombrecanal2=char(datrepspec(22));
nombrecanal3=char(datrepspec(23));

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

set(handles.text5,'string',['Estación: ',char(datrepspec(1))]);%Nombre de estacion
set(handles.text6,'string',['Ubicación: Latitud: ',latiestpr]); %Latitud
set(handles.text7,'string',['Longitud: ',longestpr]); %Longitud
set(handles.text8,'string',['Alt.(msnm): ',asnmestpr]); %altura sobre el nivel del mar
set(handles.text9,'string',['Unidad Acel.: ',char(datrepspec(5))]); %Unidad Acel.
set(handles.text10,'string',['Grupo de Sismos con Distancia Epicentral de: ',diepminpr, ' a ', diepmaxpr,'km;']); %Distancia Epicentral
set(handles.text11,'string',['Profundidad de ',profminpr,' a ',profmaxpr,'km y']); %Profundidad
set(handles.text12,'string',['Magnitudes de ',magnminpr,' a ',magnmaxpr,'Mb']); %Magnitud
set(handles.text13,'string',['Tipo de Filtro ',char(datrepspec(12))]);
set(handles.text14,'string',['Número de Eventos Procesados: ',numevepropr]);
set(handles.text15,'string',['Total de Registros Existentes: ',totregpr]);
%Configuro figuras para graficos...
axes(handles.canal1);
hold on;
xlabel('Periodo (T) seg.','FontSize',8);
ylabel(['Sa/Sa(0) Componente ' nombrecanal1],'FontSize',8);
title(['Componente ' nombrecanal1]);
set(handles.canal1,'FontSize',8);
axes(handles.canal2);
hold on;
xlabel('Periodo (T) seg.','FontSize',8);
ylabel(['Sa/Sa(0) Componente ' nombrecanal2],'FontSize',8);
title(['Componente ' nombrecanal2]);
set(handles.canal2,'FontSize',8);    
axes(handles.canal3);
hold on;
xlabel('Periodo (T) seg.','FontSize',8);
ylabel(['Sa/Sa(0) Componente ' nombrecanal3],'FontSize',8);
title(['Componente ' nombrecanal3]);
set(handles.canal3,'FontSize',8); 
%Preparo información para subir graficos
numeventos=cell2mat(datrepspec(14));
Tdef=0:0.05:3;
for i=1:numeventos
    for j=1:61
       indC1=j+13;
       indC2=j+74;
       indC3=j+135;
       SaNC1(j)=cell2mat(listaevtpro(i,indC1));
       SaNC2(j)=cell2mat(listaevtpro(i,indC2));
       SaNC3(j)=cell2mat(listaevtpro(i,indC3));
    end
    %subo graficas
    axes(handles.canal1);
    plot(Tdef,SaNC1);
    axes(handles.canal2);
    plot(Tdef,SaNC2);
    axes(handles.canal3);
    plot(Tdef,SaNC3);
end
%Descargo Envolvente y Media+Desviación Estandar
for j=1:61
    indC1=j+13;
    indC2=j+74;
    indC3=j+135;
    EnvC1(j)=cell2mat(listaevtpro(numeventos+1,indC1));
    EnvC2(j)=cell2mat(listaevtpro(numeventos+1,indC2));
    EnvC3(j)=cell2mat(listaevtpro(numeventos+1,indC3));
    pmasdC1(j)=cell2mat(listaevtpro(numeventos+2,indC1));
    pmasdC2(j)=cell2mat(listaevtpro(numeventos+2,indC2));
    pmasdC3(j)=cell2mat(listaevtpro(numeventos+2,indC3));
end
%Se verifica si se adiciona Envolvente y Madia+Desviación Estandar
if and(valenv==1,valmmd==1)
   %se adiciona envolvente y media + desviación estandar
   axes(handles.canal1);
   pec1=plot(Tdef,EnvC1);
   pec1.LineWidth=2;
   pec1.Color=[0.7 0.07 0.07]; %Asigno Color Rojo semi-obscuro código RGB
   pc1=plot(Tdef,pmasdC1);
   pc1.LineWidth=2;
   pc1.Color=[0.07 0.07 0.7];  %Asigno Color Azul semi-obscuro código RGB
 
   axes(handles.canal2);
   pec2=plot(Tdef,EnvC2);
   pec2.LineWidth=2;
   pec2.Color=[0.7 0.07 0.07];
   pc2=plot(Tdef,pmasdC2);
   pc2.LineWidth=2;
   pc2.Color=[0.07 0.07 0.7];
   
   axes(handles.canal3);
   pec3=plot(Tdef,EnvC3);
   pec3.LineWidth=2;
   pec3.Color=[0.7 0.07 0.07];
   pc3=plot(Tdef,pmasdC3);
   pc3.LineWidth=2;
   pc3.Color=[0.07 0.07 0.7];
else
   if and(valenv==1,valmmd==0)
      %se adiciona solo envolvente
     axes(handles.canal1);
     pec1=plot(Tdef,EnvC1);
     pec1.LineWidth=2;
     pec1.Color=[0.7 0.07 0.07];

     axes(handles.canal2);
     pec2=plot(Tdef,EnvC2);
     pec2.LineWidth=2;
     pec2.Color=[0.7 0.07 0.07];
     
     axes(handles.canal3);
     pec3=plot(Tdef,EnvC3);
     pec3.LineWidth=2;
     pec3.Color=[0.7 0.07 0.07];
   else
       if and(valenv==0,valmmd==1)
          % se adiciona solo media mas desviacion estandar
         axes(handles.canal1);
         pc1=plot(Tdef,pmasdC1);
         pc1.LineWidth=2;
         pc1.Color=[0.07 0.07 0.7];
         
         axes(handles.canal2);
         pc2=plot(Tdef,pmasdC2);
         pc2.LineWidth=2;
         pc2.Color=[0.07 0.07 0.7];

         axes(handles.canal3);
         pc3=plot(Tdef,pmasdC3);
         pc3.LineWidth=2;
         pc3.Color=[0.07 0.07 0.7];
       end
   end
end
%preparo hoja para guardar en archivo PDF.
fig = handles.figure1;
set(gcf,'PaperPositionMode','auto')
set(gcf,'PaperUnits','centimeters')
set(gcf,'PaperSize',[21 29.7])
set(gcf,'PaperOrientation','landscape')
set(gcf,'Renderer','opengl')
pathpdf=char(datrepspec(18));
nomarchrep=char(datrepspec(17));
if isempty(pathpdf)
    print(fig,nomarchrep,'-dpdf','-r0','-fillpage')
else
     dirynom=[pathpdf nomarchrep];
    print(fig,dirynom,'-dpdf','-r0','-fillpage')        
end  



% --- Outputs from this function are returned to the command line.
function varargout = RepSpecAcel_OutputFcn(hObject, eventdata, handles) 
% varargout  cell array for returning output args (see VARARGOUT);
% hObject    handle to figure
% eventdata  reserved - to be defined in a future version of MATLAB
% handles    structure with handles and user data (see GUIDATA)

% Get default command line output from handles structure
varargout{1} = handles.output;
