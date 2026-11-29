function [ f,E] = EspFourier(Senal)
%% ESPECTRO DE FOURIER
    % Determina los componentes de frecuencia de una senal ruidosa
%ENTRADA:
    % Senal: matriz de tiempo y aceleracion [T A] de nx2,
%SALIDA:
    % f= matriz de Frecuencia
    % P1: Espectro de Fourier
t=Senal(:,1); %Vector de tiempo
A=Senal(:,2); %Aceleracion
Fmuestreo=1/(t(2,1)-t(1,1)); %Frecuencia de muestreo
TF=fft(A); %Transformada de Fourier
L=size(A,1); %Longitud de la senal
% T=1/Fmuestreo; %Periodo de muestreo o dt
P2=abs(TF/L);
P1=P2(2:L/2+1); % AMPLITUD
P1(2:end-1)=2*P1(2:end-1);
f=Fmuestreo*(1:(L/2))/L; %FRECUENCIA
f=f';
%TRANSFORMADA DE FOURIER= f,P1

E=TF.*conj(TF);
T=Fmuestreo*L;                  %Fmuestreo/L;
E=2*E(2:L/2+1)/(2*pi*T);
% maxE=max(E);
% E=E/maxE;
%ESPECTRO DE FOURIER= f, E

end

