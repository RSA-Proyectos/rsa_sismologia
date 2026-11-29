function [ t,Afil,Vfil,Dfil ] = FiltroButterworth(Senal,N,finf,fsup,tdfil )
%% FILTRO BUTTERWORTH
%ENTRADA:
    % Senal: matriz de tiempo y aceleracion [T A] de nx2,
    % N: Orden del filtro (ejm: 4)
    % finf: Frecuencia Inferior[Hertz] (ejm: 0.1) #Nunca puede ser cero.
    % fsup: Frecuencia Superior[Hertz] (ejm: 25)
%SALIDA:
    % t= matriz de tiempo de nx1
    % Afil: matriz Aceleracion filtrada de nx1
    % Vfil: matriz Velocidad filtrada de nx1
    % Dfil: matriz Desplazamiento filtrado de nx1
t=Senal(:,1);
A=Senal(:,2);
Fmuestreo=1/(t(2,1)-t(1,1)); %Frecuencia de muestreo
% N=4;     %Orden del Filtro
% finf=0.1; %Frecuencia inferior
% fsup=30; %Frecuencia superior
%Rp=1;       %atenuación máxima del pasabanda
%Rs=60;      %Atenuación mínima del stopbanda
W1 = finf/(Fmuestreo/2);  %Frecuencia digital normalizada         
W2 = fsup/(Fmuestreo/2);  %Frecuencia digital normalizada
Wn=[W1 W2];
%T=1/Fmuestreo;     %Período de muestreo
%L=size(A,1);     %Longitud de la señal
%[N, Wn] = buttord(Wp, Ws, Rp, Rs)
%f = Fmuestreo*(0:(L/2))/L;
%[b,a] = ellip(N,Rp,Rs,Wn)
switch tdfil
     case 'Pasa Bajos'
       [b,a] = butter(N,W2,'low');
       Afil = filter(b,a,A);
     case 'Pasa Altos'  
       [b,a] = butter(N,W2,'high');
       Afil = filter(b,a,A);
     case 'Pasa Banda'
       [b,a] = butter(N,Wn,'bandpass');
       Afil = filter(b,a,A);
    case 'Bandstop'
       [b,a] = butter(N,Wn,'stop');
       Afil = filter(b,a,A);
end        
Apfil=[t Afil];
Vpfil=IntegralNumerica(Apfil);
Dpfil=IntegralNumerica(Vpfil);
Vfil=Vpfil(:,2);
Dfil=Dpfil(:,2);
end

