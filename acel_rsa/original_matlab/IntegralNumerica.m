function [integrado] = IntegralNumerica(archivo)
%archivo=   matriz(nx2)=[T A], donde puede ser A aceleracion o velocidad
%integrado= matriz(nx2)=[T I], donde I es la integral
            % n: es el numero de datos
n=size(archivo,1); %numero de datos
dt=archivo(2,1)-archivo(1,1); %Intervalo de tiempo
integrado(n,2)=0; %Preasignacion de memoria
integrado(:,1)=archivo(:,1); %Almacena la matriz de tiempo
for i=1:n-1
    anterior=integrado(i,2);
    fa=archivo(i,2);
    fb=archivo(i+1,2);
    integrado(i+1,2)= anterior+dt*(fa+fb)/2;
end



