% CORRECCION LINEA BASE (ALGORITMO TESIS)
function [ T,Acorreg,Vcorreg,Dcorreg] = Correccion(Acel)
%Acel=   matriz(nx2)=[T A], donde A es la aceleracion y T el tiempo
%corregido= matriz(nx2)=[T Acorreg Vcorreg Dcorreg], donde T es el tiempo, A aceleracion,V velocidad, D desplazamiento corregidos.
            % n: es el numero de datos
n=size(Acel,1);
Vel=IntegralNumerica(Acel); %[T Velocidad]
Des=IntegralNumerica(Vel);  %[T Desplazamiento]
T=Acel(:,1); %Tiempo
%T(1,1)
dt=Acel(2,1)-Acel(1,1);
% Preasignacion de memoria para que corra mas rapido el programa
A1i(n-1,1)=0;
A2i(n-1,1)=0;
A3i(n-1,1)=0;
%
for i=1:n-1
    ti=T(i,1); ti1=T(i+1,1);
    ai=Acel(i,2); ai1=Acel(i+1,2);
    vi=Vel(i,2);
    A1i(i,1)=0.5*vi*dt*(ti+ti1)+(1/24)*dt^2*(ai*(3*ti+5*ti1)+ai1*(ti+3*ti1));
    A2i(i,1)=(1/3)*vi*dt*(ti^2+ti*ti1+ti1^2)+(1/60)*dt^2*(ai*(4*ti^2+7*ti*ti1+9*ti1^2)+ai1*(ti^2+3*ti*ti1+6*ti1^2));
    A3i(i,1)=(1/4)*vi*dt*(ti^3+ti^2*ti1+ti*ti1^2+ti1^3)+(1/120)*dt^2*(ai*(5*ti^3+9*ti^2*ti1+12*ti*ti1^2+14*ti1^3)+ai1*(ti^3+3*ti^2*ti1+6*ti*ti1^2+10*ti1^3));
end
A1=sum(A1i); A2=sum(A2i); A3=sum(A3i);
%
tT=T(n,1)-T(1,1);
% W=378000/(tT^7);
S11=300/(tT^3); S12=-900/(tT^4); S13=630/(tT^5);
S22=2880/(tT^5); S23=-2100/(tT^6); S33=1575/(tT^7);
S21=S12; S31=S13; S32=S23;
%
C0=S11*A1+S12*A2+S13*A3;
C1=S21*A1+S22*A2+S23*A3;
C2=S31*A1+S32*A2+S33*A3;
% Preasignacion de memoria para que corra mas rapido el programa  
Acorreg(n,1)=0;
Vcorreg(n,1)=0;
Dcorreg(n,1)=0;
%Correcion
for i=1:n
    ti=T(i,1); ai=Acel(i,2); vi=Vel(i,2); di=Des(i,2);
    Acorreg(i,1)=ai-C0-2*C1*ti-3*C2*ti^2;
    Vcorreg(i,1)=vi-C0*ti-C1*ti^2-C2*ti^3;
    Dcorreg(i,1)=di-0.5*C0*ti^2-1/3*C1*ti^3-1/4*C2*ti^4;
end
end