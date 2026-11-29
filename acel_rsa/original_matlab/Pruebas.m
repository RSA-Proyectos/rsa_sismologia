clear all;
v1 = 20191115121300;
v2 = 2019;
v3 = 11;
v4 = 15;
v5 = 13;
v6 = 56;
v7 = 20.20;
v8 = -3.0110;
v9 = -78.9999;
v10 = 101.15;
v16 = 4.1;
v17 = 'Mb';
v18 = 'RSA';
v19 = 'Cuenca sur';
ind2=1;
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
datsisenc{ind2,12}=v17;
datsisenc{ind2,13}=v18;
datsisenc{ind2,14}=v19;
ind2=2;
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
datsisenc{ind2,12}=v17;
datsisenc{ind2,13}=v18;
datsisenc{ind2,14}=v19;
disp(datsisenc(1,:));
disp(datsisenc(2,:));
datossismo(:)=datsisenc(2,:);

%datossismo(1)=datsisenc(2,1);
%datossismo(2)=datsisenc(2,2);
%datossismo(3)=datsisenc(2,3);
%datossismo(4)=datsisenc(2,4);
%datossismo(5)=datsisenc(2,5);
%datossismo(6)=datsisenc(2,6);
%datossismo(7)=datsisenc(2,7);
%datossismo(8)=datsisenc(2,8);
%datossismo(9)=datsisenc(2,9);
%datossismo(10)=datsisenc(2,10);
%datossismo(11)=datsisenc(2,11);
%datossismo(12)=datsisenc(2,12);
%datossismo(13)=datsisenc(2,13);
%datossismo(14)=datsisenc(2,14);

disp(datossismo(:));
msgbox('probando','mensaje');